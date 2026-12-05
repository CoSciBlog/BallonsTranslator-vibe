import threading
import unittest
from types import SimpleNamespace
from unittest import mock

import httpx

from ballontranslator.modules.exceptions import (
    LLMAuthenticationError,
    LLMOutputLimitError,
    LLMRequestStopped,
)
from ballontranslator.modules.llm_chat import (
    LLMChatRequester,
    LLMChatRequestError,
    ollama_native_chat_payload,
    openai_chat_completion_args,
    openai_json_response_format,
)
from ballontranslator.utils.llm_profiles import THINKING_AUTO, THINKING_ENABLED, default_profile


class FakeAuthError(Exception):
    pass


class FakeStatusError(Exception):
    def __init__(self, message: str = 'provider says no') -> None:
        self.response = SimpleNamespace(
            json=lambda: {'error': {'message': message}},
            text='raw',
        )
        super().__init__('status')


class FakeOpenAI:
    AuthenticationError = FakeAuthError
    APIStatusError = FakeStatusError


class RequesterHarness(LLMChatRequester):
    def __init__(self) -> None:
        super().__init__()
        self.values = {
            'delay': 0.0,
            'max requests per minute': 0,
            'proxy': '',
        }
        self.logs = []
        self.logger = SimpleNamespace(
            debug=self.logs.append,
            error=self.logs.append,
            warning=self.logs.append,
        )

    def get_param_value(self, name: str):
        return self.values[name]


class LLMChatRequesterTest(unittest.TestCase):
    def test_native_ollama_enabled_thinking_uses_boolean_control(self) -> None:
        payload = ollama_native_chat_payload({
            'model': 'qwen3',
            'messages': [],
            'reasoning_effort': THINKING_ENABLED,
        }, 4096)
        self.assertIs(payload['think'], True)

        default_context = ollama_native_chat_payload({
            'model': 'qwen3',
            'messages': [],
            'reasoning_effort': THINKING_ENABLED,
        }, 0)
        self.assertNotIn('num_ctx', default_context['options'])

    def test_detected_ollama_controls_use_native_api_with_default_context(self) -> None:
        profile = default_profile('Ollama')
        profile.model = 'qwen3'
        profile.ollama_context_length = 0
        profile.ollama_thinking_model = profile.model
        profile.ollama_thinking_supported = True
        expected = object()
        with (
            mock.patch.object(
                self.requester,
                '_request_ollama_native',
                return_value=expected,
            ) as native_request,
            mock.patch.object(self.requester, '_openai_module') as openai_module,
        ):
            result = self.requester.request_chat_completion(profile, {
                'model': profile.model,
                'messages': [],
            })

        self.assertIs(result, expected)
        native_request.assert_called_once()
        openai_module.assert_not_called()

    def setUp(self) -> None:
        self.requester = RequesterHarness()
        self.profile = default_profile('OpenAI')
        self.profile.api_key = 'sk-demo'

    def test_provider_args_preserve_native_openai_compatibility(self):
        self.assertEqual(
            openai_chat_completion_args(self.profile, 'gpt-5.5'),
            {'max_completion_tokens': 8192},
        )
        self.assertEqual(
            openai_chat_completion_args(self.profile, 'gpt-4o'),
            {
                'top_p': 1.0,
                'temperature': 0.1,
                'max_tokens': 8192,
            },
        )

        self.profile.base_url = 'https://openrouter.ai/api/v1'
        self.assertEqual(
            openai_chat_completion_args(self.profile, 'openai/gpt-5.5'),
            {'max_tokens': 8192},
        )

        self.profile.base_url = (
            'https://api.openai.com/v1/chat/completions'
        )
        self.assertEqual(
            openai_chat_completion_args(self.profile, 'gpt-5.5'),
            {'max_completion_tokens': 8192},
        )

    def test_native_ollama_context_request_uses_profile_num_ctx(self) -> None:
        profile = default_profile('Ollama')
        profile.model = 'qwen:8b-q4_k_m'
        profile.ollama_context_length = 32768
        response = mock.Mock()
        response.status_code = 200
        response.json.return_value = {
            'message': {'content': '{"translation":"Hello"}'},
            'done_reason': 'stop',
            'prompt_eval_count': 7,
            'eval_count': 5,
        }
        client = mock.Mock()
        client.post.return_value = response

        with (
            mock.patch.object(self.requester, '_http_client', return_value=client),
            mock.patch.object(self.requester, '_respect_delay') as delay,
            mock.patch.object(self.requester, '_openai_module') as openai_module,
        ):
            result = self.requester.request_chat_completion(profile, {
                'model': profile.model,
                'messages': [{'role': 'user', 'content': 'Translate.'}],
                'max_tokens': 2048,
                'response_format': {'type': 'json_object'},
            })

        delay.assert_called_once_with()
        openai_module.assert_not_called()
        endpoint = client.post.call_args.args[0]
        payload = client.post.call_args.kwargs['json']
        self.assertEqual(endpoint, 'http://localhost:11434/api/chat')
        self.assertEqual(payload['options']['num_ctx'], 32768)
        self.assertEqual(payload['options']['num_predict'], 2048)
        self.assertEqual(payload['format'], 'json')
        self.assertEqual(result.usage.total_tokens, 12)
        self.assertEqual(result.content, '{"translation":"Hello"}')
        client.close.assert_called_once_with()

    def test_detected_ollama_stops_apply_only_to_the_matching_request_model(self) -> None:
        profile = default_profile('Ollama')
        profile.model = profile.ollama_thinking_model = 'inkling'
        profile.ollama_thinking_supported = True
        profile.thinking_level_options = [THINKING_AUTO]
        profile.ollama_context_length = 4096
        profile.ollama_stop_sequences = ['<|content_model_end_sampling|>']
        client = mock.Mock()
        client.post.return_value.status_code = 200
        client.post.return_value.json.return_value = {
            'message': {'content': '266', 'thinking': 'separate channel'}, 'done_reason': 'stop',
        }
        with mock.patch.object(self.requester, '_http_client', return_value=client):
            for model, extra, expected in (
                ('inkling', {}, profile.ollama_stop_sequences),
                ('inkling', {'stop': ['custom']}, ['custom']),
                ('vision-model', {}, None),
            ):
                with self.subTest(model=model, extra=extra):
                    result = self.requester.request_chat_completion(profile, {
                        'model': model, 'messages': [], **extra,
                    })
                    payload = client.post.call_args.kwargs['json']
                    self.assertEqual(payload['options'].get('stop'), expected)
                    self.assertNotIn('think', payload)
                    self.assertEqual(result.content, '266')

        profile.ollama_context_length = 0
        sdk = mock.Mock()
        sdk.chat.completions.create.return_value.choices = [
            SimpleNamespace(message=SimpleNamespace(content='266'), finish_reason='stop'),
        ]
        with mock.patch.object(self.requester, '_initialize_client', return_value=sdk):
            result = self.requester.request_chat_completion(profile, {'model': 'inkling', 'messages': []})
        sdk.chat.completions.create.assert_called_once_with(
            model='inkling', messages=[], stop=profile.ollama_stop_sequences,
        )
        self.assertEqual(result.content, '266')

    def test_native_ollama_auto_thinking_retries_empty_content_disabled(self) -> None:
        profile = default_profile('Ollama')
        profile.model = 'qwen3'
        profile.ollama_context_length = 32768
        empty_response = mock.Mock(status_code=200)
        empty_response.json.return_value = {
            'message': {'content': ''},
            'done_reason': 'stop',
            'prompt_eval_count': 7,
            'eval_count': 1,
        }
        translated_response = mock.Mock(status_code=200)
        translated_response.json.return_value = {
            'message': {'content': '{"1":"Hello"}'},
            'done_reason': 'stop',
            'prompt_eval_count': 7,
            'eval_count': 5,
        }
        client = mock.Mock()
        client.post.side_effect = (empty_response, translated_response)

        with (
            mock.patch.object(self.requester, '_http_client', return_value=client),
            mock.patch.object(self.requester, '_respect_delay'),
        ):
            result = self.requester.request_chat_completion(profile, {
                'model': profile.model,
                'messages': [{'role': 'user', 'content': 'Translate.'}],
                'max_tokens': 2048,
                'response_format': {'type': 'json_object'},
            })

        self.assertEqual(result.content, '{"1":"Hello"}')
        self.assertEqual(client.post.call_count, 2)
        first_payload = client.post.call_args_list[0].kwargs['json']
        retry_payload = client.post.call_args_list[1].kwargs['json']
        self.assertNotIn('think', first_payload)
        self.assertIs(retry_payload['think'], False)
        self.assertTrue(any(
            'empty content' in str(message)
            for message in self.requester.logs
        ))

    def test_native_ollama_explicit_thinking_keeps_empty_response(self) -> None:
        profile = default_profile('Ollama')
        profile.model = 'qwen3'
        profile.ollama_context_length = 32768
        profile.thinking_level = THINKING_ENABLED
        response = mock.Mock(status_code=200)
        response.json.return_value = {
            'message': {'content': ''},
            'done_reason': 'stop',
        }
        client = mock.Mock()
        client.post.return_value = response

        with (
            mock.patch.object(self.requester, '_http_client', return_value=client),
            mock.patch.object(self.requester, '_respect_delay'),
        ):
            result = self.requester.request_chat_completion(profile, {
                'model': profile.model,
                'messages': [{'role': 'user', 'content': 'Translate.'}],
                'reasoning_effort': THINKING_ENABLED,
            })

        self.assertEqual(result.content, '')
        client.post.assert_called_once()
        self.assertIs(client.post.call_args.kwargs['json']['think'], True)

    def test_native_ollama_payload_converts_vision_data_urls(self) -> None:
        payload = ollama_native_chat_payload({
            'model': 'vision:8b',
            'messages': [{
                'role': 'user',
                'content': [
                    {'type': 'text', 'text': 'Read this.'},
                    {'type': 'image_url', 'image_url': {
                        'url': 'data:image/png;base64,QUJD',
                    }},
                ],
            }],
        }, 4096)
        self.assertEqual(payload['messages'][0], {
            'role': 'user', 'content': 'Read this.', 'images': ['QUJD'],
        })
        self.assertEqual(payload['options']['num_ctx'], 4096)

    def test_gpt_sampling_omission_is_endpoint_independent(self) -> None:
        for provider in ('OpenAI', 'OpenRouter', 'LM Studio'):
            profile = default_profile(provider)
            for model in ('gpt-5.5', 'gpt-5.6-luna', 'gpt-6-astra', 'openai/gpt-5.6-luna'):
                with self.subTest(provider=provider, model=model):
                    args = openai_chat_completion_args(profile, model)
                    self.assertNotIn('temperature', args)
                    self.assertNotIn('top_p', args)
                    token_key = 'max_completion_tokens' if provider == 'OpenAI' else 'max_tokens'
                    self.assertEqual(args, {token_key: profile.max_tokens})
            for model in ('gpt-5.4', 'gpt-4o', 'deepseek-v4-flash'):
                with self.subTest(provider=provider, model=model):
                    args = openai_chat_completion_args(profile, model)
                    self.assertEqual(args['temperature'], profile.temperature)
                    self.assertEqual(args['top_p'], profile.top_p)

    def test_reasoning_control_maps_provider_specific_disable_requests(self):
        self.profile.thinking_level = 'None'
        automatic = openai_chat_completion_args(
            self.profile,
            'gpt-5.5',
        )
        self.assertNotIn('reasoning_effort', automatic)
        self.assertNotIn('extra_body', automatic)

        self.profile.thinking_level = 'Disabled'
        native_openai = openai_chat_completion_args(
            self.profile,
            'gpt-5.5',
        )
        self.assertEqual(native_openai['reasoning_effort'], 'none')

        self.profile.base_url = (
            'https://api.deepseek.com/v1/chat/completions'
        )
        deepseek = openai_chat_completion_args(
            self.profile,
            'deepseek-v4-flash-vision-exp',
        )
        self.assertEqual(
            deepseek['extra_body'],
            {'thinking': {'type': 'disabled'}},
        )
        self.assertNotIn('reasoning_effort', deepseek)

        self.profile.base_url = 'https://openrouter.ai/api/v1'
        openrouter = openai_chat_completion_args(
            self.profile,
            'deepseek/deepseek-v4-flash-vision-exp',
        )
        self.assertEqual(
            openrouter['extra_body'],
            {'reasoning': {'effort': 'none'}},
        )

        self.profile.thinking_level = 'low'
        explicit = openai_chat_completion_args(
            self.profile,
            'deepseek/deepseek-v4-flash-vision-exp',
        )
        self.assertEqual(explicit['reasoning_effort'], 'low')
        self.assertNotIn('extra_body', explicit)

    def test_json_response_format_preserves_strict_and_compatible_shapes(self):
        schema = {'type': 'object', 'properties': {}}
        self.profile.json_schema_response_format = True

        strict = openai_json_response_format(
            self.profile,
            'demo_response',
            schema,
        )
        self.profile.json_schema_response_format = False
        compatible = openai_json_response_format(
            self.profile,
            'demo_response',
            schema,
        )

        self.assertEqual(strict, {
            'type': 'json_schema',
            'json_schema': {
                'name': 'demo_response',
                'strict': True,
                'schema': schema,
            },
        })
        self.assertIs(strict['json_schema']['schema'], schema)
        self.assertEqual(compatible, {'type': 'json_object'})

    def test_request_returns_normalized_content_and_usage(self):
        usage = SimpleNamespace(total_tokens=3)
        completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content='hello'),
                finish_reason='stop',
            )],
            usage=usage,
        )
        completions = SimpleNamespace(create=mock.Mock(return_value=completion))
        client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
        api_args = {'model': 'gpt-5.5', 'messages': []}

        with (
            mock.patch.object(
                self.requester, '_openai_module', return_value=FakeOpenAI
            ),
            mock.patch.object(
                self.requester, '_initialize_client', return_value=client
            ),
            mock.patch.object(self.requester, '_respect_delay') as delay,
        ):
            result = self.requester.request_chat_completion(
                self.profile, api_args
            )

        delay.assert_called_once_with()
        completions.create.assert_called_once_with(**api_args)
        self.assertEqual(result.content, 'hello')
        self.assertIs(result.usage, usage)
        self.assertEqual(result.finish_reason, 'stop')

    def test_request_raises_actionable_output_limit(self):
        self.profile.max_tokens = 1234
        self.profile.thinking_level = 'low'
        usage = SimpleNamespace(
            prompt_tokens=10,
            completion_tokens=1234,
            total_tokens=1244,
        )
        completion = SimpleNamespace(
            choices=[SimpleNamespace(
                message=SimpleNamespace(content='{"partial":'),
                finish_reason='length',
            )],
            usage=usage,
        )
        client = SimpleNamespace(chat=SimpleNamespace(
            completions=SimpleNamespace(
                create=mock.Mock(return_value=completion)
            )
        ))

        with (
            mock.patch.object(
                self.requester, '_openai_module', return_value=FakeOpenAI
            ),
            mock.patch.object(
                self.requester, '_initialize_client', return_value=client
            ),
            mock.patch.object(self.requester, '_respect_delay'),
        ):
            with self.assertRaisesRegex(
                LLMOutputLimitError,
                r'Max Tokens: 1234.*Thinking Level: low',
            ):
                self.requester.request_chat_completion(
                    self.profile,
                    {'model': 'demo-model', 'messages': []},
                )

    def test_request_normalizes_authentication_and_status_errors(self):
        def client_for(error: Exception):
            completions = SimpleNamespace(
                create=mock.Mock(side_effect=error)
            )
            return SimpleNamespace(
                chat=SimpleNamespace(completions=completions)
            )

        with (
            mock.patch.object(
                self.requester, '_openai_module', return_value=FakeOpenAI
            ),
            mock.patch.object(self.requester, '_respect_delay'),
            mock.patch.object(
                self.requester,
                '_initialize_client',
                return_value=client_for(FakeAuthError('bad key')),
            ),
        ):
            with self.assertRaisesRegex(LLMAuthenticationError, 'Authentication failed'):
                self.requester.request_chat_completion(self.profile, {})

        provider_error = FakeStatusError()
        with (
            mock.patch.object(
                self.requester, '_openai_module', return_value=FakeOpenAI
            ),
            mock.patch.object(self.requester, '_respect_delay'),
            mock.patch.object(
                self.requester,
                '_initialize_client',
                return_value=client_for(provider_error),
            ),
        ):
            with self.assertRaisesRegex(
                LLMChatRequestError, 'provider says no'
            ) as caught:
                self.requester.request_chat_completion(self.profile, {})
        self.assertIs(caught.exception.provider_error, provider_error)

    def test_client_is_reused_for_the_same_profile_and_proxy(self):
        client = object()
        openai = SimpleNamespace(OpenAI=mock.Mock(return_value=client))
        http_client = object()
        with (
            mock.patch.object(
                self.requester, '_openai_module', return_value=openai
            ),
            mock.patch.object(
                self.requester, '_http_client', return_value=http_client
            ),
        ):
            first = self.requester._initialize_client(self.profile)
            second = self.requester._initialize_client(self.profile)

        self.assertIs(first, client)
        self.assertIs(second, client)
        openai.OpenAI.assert_called_once_with(
            api_key='sk-demo',
            base_url='https://api.openai.com/v1',
            http_client=http_client,
        )

    def test_full_chat_endpoint_is_requested_once(self):
        requested_urls = []

        def respond(request: httpx.Request) -> httpx.Response:
            requested_urls.append(str(request.url))
            return httpx.Response(200, json={
                'id': 'chatcmpl-test',
                'object': 'chat.completion',
                'created': 0,
                'model': 'test-model',
                'choices': [{
                    'index': 0,
                    'message': {'role': 'assistant', 'content': 'ok'},
                    'finish_reason': 'stop',
                }],
            })

        self.profile.base_url = (
            'https://openrouter.ai/api/v1/chat/completions/'
        )
        with (
            httpx.Client(transport=httpx.MockTransport(respond)) as http_client,
            mock.patch.object(
                self.requester, '_http_client', return_value=http_client
            ),
            mock.patch.object(self.requester, '_respect_delay'),
        ):
            result = self.requester.request_chat_completion(
                self.profile,
                {'model': 'test-model', 'messages': []},
            )

        self.assertEqual(result.content, 'ok')
        self.assertEqual(
            requested_urls,
            ['https://openrouter.ai/api/v1/chat/completions'],
        )

    def test_wait_remains_stop_aware(self):
        stop_event = threading.Event()
        stop_event.set()
        self.requester.set_stop_event(stop_event)

        with self.assertRaises(LLMRequestStopped):
            self.requester._wait(5)


if __name__ == '__main__':
    unittest.main()
