from dataclasses import replace
import json
import traceback
from typing import Dict, List, Optional, Sequence, Tuple, Union, TYPE_CHECKING

import cv2
import numpy as np

if TYPE_CHECKING:
    from ..codex import CodexTurnState

from ..context.errors import (
    ContextLengthError,
    is_context_length_error,
)
from ..context.glossary import (
    GlossaryEntry as ContextGlossaryEntry,
    load_glossary,
    select_glossary,
)
from ballontranslator.glossary.integration import (
    merge_prompt_entries,
    project_prompt_entries,
)
from ..context.history import (
    ContextAction,
    ContextDiagnostic,
    ContextReason,
    HISTORY_LOW_WATER_RATIO,
    HistoryPage,
    HistoryWindow,
    HistoryWindowKey,
    RenderedHistoryPage,
    eligible_history_for_request,
    window_rebuild_reason,
)
from ..context.token_usage import (
    format_completion_token_usage,
    format_prompt_cache_diagnostics,
    messages_token_count,
)
from ..context.translation_context import (
    MemoryCheckpoint,
    PageSummary,
    RequestContext,
    fit_page_summaries,
    memory_checkpoint,
    memory_compaction_messages,
    memory_message_content,
    memory_window_signature,
    page_summary_context_token_count,
    recover_context_length,
    recover_output_limit,
    saved_page_summary_text,
    snapshot_adjacent_page_context,
    snapshot_page_summaries,
)
from ..llm_chat import (
    LLMChatResult,
    LLMChatRequester,
    LLMChatRequestError,
    gpt_model_version,
    openai_chat_completion_args,
    openai_json_response_format,
)
from ..llm_vision import EncodedChatImage, encode_chat_image
from .base import BaseTranslator, postprocess_translation_text, register_translator
from .trans_google import GoogleTranslateProviderPython, ProviderError
from .llm_translation_contract import (
    InvalidNumTranslations,
    ParsedTranslation,
    TranslationPromptSpec,
    assemble_translation_review_request,
    assemble_translation_request,
    parse_translation_response,
    render_assistant_response,
    render_history_page,
    render_user_prompt,
    translation_json_schema,
    translation_cache_messages,
    translation_system_prompt,
)
from ballontranslator.modules.exceptions import (
    LLMMemoryCompactionError,
    LLMModelRequiredError,
    LLMOutputLimitError,
    LLMRequestStopped,
    LLMUserActionRequiredError,
)
from ballontranslator.utils.config import (
    LLMTranslateContext,
    RunStatus,
    pcfg,
)
from ballontranslator.utils.io_utils import text_is_empty
from ballontranslator.utils.logger import logger as LOGGER
from ballontranslator.utils.llm_profiles import (
    LLMProfile,
    THINKING_AUTO,
    profile_from_config,
    runtime_profile,
)
from ballontranslator.utils.proj_imgtrans import (
    LLM_COMPACT_MEMORY_VERSION,
    LLM_VISUAL_SUMMARY_VERSION,
    ProjImgTrans,
)
from ballontranslator.utils.textblock import TextBlock


MAX_PAGE_LONG_SIDE = 1536
PAGE_IMAGE_JPEG_QUALITY = 85
GOOGLE_FIRST_PASS_REFINEMENT_PROMPT = """You are the review step of a translation pipeline.
Each input item is JSON with `source` and `draft_translation`. Compare the Google
Translate draft against the source and return a faithful, natural final translation
in the requested target language. Preserve tone, names, pronouns, honorifics,
colloquial speech, formatting, and explicit content. Correct omissions and
mistranslations. If the draft is already accurate, keep it. Output only the final
translation for each item; never include JSON fields, explanations, or notes.

Additional profile instructions:
"""


def _uses_explicit_cache(profile: LLMProfile) -> bool:
    return profile.backend == 'openai' and (gpt_model_version(profile.model) or (0, 0)) >= (5, 6)


@register_translator("LLMTranslator")
class LLMTranslator(LLMChatRequester, BaseTranslator):
    """Profile-backed translator using API chat or Codex Responses.

    Example:
        >>> parse_translation_response(
        ...     '{"translations":[{"id":1,"translation":"心"}]}', 1
        ... ).translations
        ('心',)
    """

    dependencies = ['openai>=2.8.1', 'httpx[socks,brotli]', 'tiktoken>=0.7.0']

    concate_text = False
    cht_require_convert = True
    params: Dict = {
        "description": "Translate using the selected text-capable LLM profile.",
        "max requests per minute": {
            "value": 20,
            "display_name": "Max Requests Per Minute",
            "description": "Global request limit for LLM translation.",
        },
        "delay": {
            "value": 0.3,
            "display_name": "Delay",
            "description": "Delay between LLM requests in seconds.",
        },
        "retry attempts": {
            "value": 5,
            "display_name": "Retry Attempts",
            "description": "Retries for API or parsing failures.",
        },
        "retry timeout": {
            "value": 7.0,
            "display_name": "Retry Timeout",
            "description": "Delay between retries in seconds.",
        },
        "proxy": {
            "value": "",
            "display_name": "Proxy",
            "description": "Proxy address used for LLM requests.",
        },
    }

    def __init__(
        self,
        lang_source: str,
        lang_target: str,
        *,
        profile_override: Optional[LLMProfile] = None,
        **params,
    ) -> None:
        # Benchmarks must not mutate the globally selected profile while they
        # compare several configurations in one worker. Keep a detached copy so
        # later settings edits cannot alter an in-flight request.
        self._profile_override = (
            profile_from_config(profile_override)
            if profile_override is not None
            else None
        )
        super().__init__(lang_source, lang_target, **params)

    def _setup_translator(self):
        self.lang_map['Auto'] = 'the automatically detected source language'
        self.lang_map['简体中文'] = 'Simplified Chinese'
        self.lang_map['繁體中文'] = 'Traditional Chinese'
        self.lang_map['日本語'] = 'Japanese'
        self.lang_map['English'] = 'English'
        self.lang_map['한국어'] = 'Korean'
        self.lang_map['Tiếng Việt'] = 'Vietnamese'
        self.lang_map['čeština'] = 'Czech'
        self.lang_map['Français'] = 'French'
        self.lang_map['Deutsch'] = 'German'
        self.lang_map['magyar nyelv'] = 'Hungarian'
        self.lang_map['Italiano'] = 'Italian'
        self.lang_map['Polski'] = 'Polish'
        self.lang_map['Português'] = 'Portuguese'
        self.lang_map['limba română'] = 'Romanian'
        self.lang_map['русский язык'] = 'Russian'
        self.lang_map['Español'] = 'Spanish'
        self.lang_map['Türk dili'] = 'Turkish'
        self.lang_map['украї́нська мо́ва'] = 'Ukrainian'
        self.lang_map['Thai'] = 'Thai'
        self.lang_map['Arabic'] = 'Arabic'
        self.lang_map['Malayalam'] = 'Malayalam'
        self.lang_map['Tamil'] = 'Tamil'
        self.lang_map['Hindi'] = 'Hindi'

        self._history_window: Optional[HistoryWindow] = None
        self._translation_codex_response: Optional[LLMChatResult] = None
        self._pending_visual_summaries: Dict[
            str,
            Tuple[
                Optional[Dict[str, object]],
                Dict[str, object],
            ],
        ] = {}
        self._google_provider = GoogleTranslateProviderPython()
        self._google_refinement_active = False

    @property
    def staged_project_translation(self) -> bool:
        """Run all Google drafts before any LLM request when enabled."""
        return bool(self.profile.google_first_pass)

    @property
    def profile(self) -> LLMProfile:
        profile = self._selected_profile()
        if not profile.support_text:
            raise RuntimeError(f'LLM profile "{profile.name}" does not have text translation enabled.')
        self._text_model(profile)
        if self._google_refinement_active:
            profile = replace(
                profile,
                prompt=(
                    GOOGLE_FIRST_PASS_REFINEMENT_PROMPT
                    + str(profile.prompt or '')
                ),
            )
        return profile

    def _selected_profile(self) -> LLMProfile:
        """Return the effective profile without triggering model validation."""
        return (
            profile_from_config(self._profile_override)
            if self._profile_override is not None
            else runtime_profile(
                pcfg.module.llm_profiles,
                pcfg.module.translator_llm_id,
            )
        )

    def _require_codex_sign_in(self) -> None:
        """Check account state before profile fields can raise setup errors."""
        if self._selected_profile().backend == 'codex':
            from ..codex import account
            account.require_sign_in(self.stop_event)

    @staticmethod
    def _google_language(language: str, default: str) -> str:
        codes = {
            '简体中文': 'zh-CN', '繁體中文': 'zh-TW', '日本語': 'ja',
            'English': 'en', '한국어': 'ko', 'Tiếng Việt': 'vi',
            'čeština': 'cs', 'Nederlands': 'nl', 'Français': 'fr',
            'Deutsch': 'de', 'magyar nyelv': 'hu', 'Italiano': 'it',
            'Polski': 'pl', 'Português': 'pt', 'limba română': 'ro',
            'русский язык': 'ru', 'Español': 'es', 'Türk dili': 'tr',
            'украї́нська мо́ва': 'uk', 'Thai': 'th', 'Arabic': 'ar',
            'Hindi': 'hi', 'Malayalam': 'ml', 'Tamil': 'ta',
        }
        return codes.get(language, default)

    def _google_first_step(self, source: List[str]) -> List[str]:
        profile = self.profile
        response = self._google_provider.translate(
            source,
            target_language=self._google_language(self.lang_target, 'en'),
            source_language=(
                'auto'
                if profile.google_auto_detect_source or self.lang_source == 'Auto'
                else self._google_language(self.lang_source, 'auto')
            ),
        )
        translations = response.get('translations', []) if response else []
        if len(translations) != len(source):
            raise ProviderError(
                'Google returned an unexpected translation count.'
            )
        delay = max(0.0, float(profile.google_first_pass_delay))
        if delay:
            self._wait(delay)
        return [str(text or '') for text in translations]

    @staticmethod
    def _google_review_input(source: str, draft: str) -> str:
        return json.dumps(
            {'source': source, 'draft_translation': draft},
            ensure_ascii=False,
        )

    def _refine_google_drafts(
        self,
        source: List[str],
        drafts: List[str],
        *,
        project: Optional[ProjImgTrans] = None,
        page_key: Optional[str] = None,
        commit_history_window: bool = False,
    ) -> List[str]:
        review_input = [
            self._google_review_input(original, draft)
            for original, draft in zip(source, drafts)
        ]
        fallback = bool(self.profile.google_fallback_to_draft)
        self._google_refinement_active = True
        try:
            refined = self.translate(
                review_input,
                project=project,
                page_key=page_key,
                commit_history_window=commit_history_window,
            )
        except LLMRequestStopped:
            raise
        except Exception as error:
            if not fallback:
                raise
            self.logger.warning(
                'LLM refinement failed; keeping Google translations (%s).',
                type(error).__name__,
            )
            refined = drafts
        finally:
            self._google_refinement_active = False
        result = (
            list(refined)
            if isinstance(refined, list)
            else [str(refined or '')]
        )
        if fallback:
            result = [final or draft for final, draft in zip(result, drafts)]
        return result

    def _apply_google_stage_results(
        self,
        textblk_lst: List[TextBlock],
        non_empty_ids: List[int],
        translations: List[str],
        *,
        full_page: bool,
        finalize: bool = True,
    ) -> List[str]:
        results = list(translations)
        if finalize:
            results = [
                postprocess_translation_text(
                    translation,
                    self.lang_source,
                    self.lang_target,
                    pcfg.mt_sublist,
                    letter_case=pcfg.let_letter_case,
                    convert_to_traditional=self.cht_require_convert,
                    full_page=full_page,
                    remove_line_breaks=pcfg.remove_translation_line_breaks,
                )
                for translation in results
            ]
        for translation, block_index in zip(results, non_empty_ids):
            self._store_textblock_translation(
                textblk_lst[block_index],
                translation,
            )
        return results

    def translate_first_step_textblk_lst(
        self,
        textblk_lst: List[TextBlock],
        *,
        project: Optional[ProjImgTrans] = None,
        page_key: Optional[str] = None,
        full_page: bool = False,
    ) -> None:
        """Save Google drafts for one page without starting the LLM."""
        del project, page_key
        _ = self.profile
        non_empty_ids, sources, _translations = (
            self._prepare_textblock_sources(textblk_lst)
        )
        if not sources:
            return
        drafts = self._google_first_step(sources)
        self._apply_google_stage_results(
            textblk_lst,
            non_empty_ids,
            drafts,
            full_page=full_page,
            finalize=False,
        )

    def refine_textblk_lst(
        self,
        textblk_lst: List[TextBlock],
        *,
        project: Optional[ProjImgTrans] = None,
        page_key: Optional[str] = None,
        full_page: bool = False,
    ) -> None:
        """Refine a page after its Google draft has been persisted."""
        non_empty_ids, sources, _translations = (
            self._prepare_textblock_sources(textblk_lst)
        )
        if not sources:
            return
        drafts = [
            str(textblk_lst[index].translation or '')
            for index in non_empty_ids
        ]
        refined = self._refine_google_drafts(
            sources,
            drafts,
            project=project,
            page_key=page_key,
            commit_history_window=full_page,
        )
        finalized = self._apply_google_stage_results(
            textblk_lst,
            non_empty_ids,
            refined,
            full_page=full_page,
        )
        self._update_project_glossary(project, sources, finalized)

    @staticmethod
    def _text_model(profile: LLMProfile) -> str:
        model = str(profile.model or '').strip()
        model_options = [str(option).strip() for option in profile.model_options if str(option).strip()]
        if not model or not model_options:
            raise LLMModelRequiredError(profile.id, profile.name)
        return model

    def translation_run_description(self) -> str:
        """Describe the effective LLM context settings for run diagnostics."""
        profile = self.profile
        vision_enabled = bool(pcfg.module.llm_translate_vision)
        summary_memory_enabled = bool(
            pcfg.module.llm_translate_summary_memory
        )
        overwrite_summary = summary_memory_enabled and bool(
            pcfg.module.llm_translate_overwrite_summary
        )
        model = self._text_model(profile)
        response_format = (
            'json_schema'
            if profile.json_schema_response_format
            else 'json_object'
        )
        output_limit = (
            '' if profile.backend == 'codex'
            else f'max_output_tokens={profile.max_tokens!r}, '
        )
        cache_mode = 'explicit' if _uses_explicit_cache(profile) else 'implicit'
        transport = (
            f"transport={'websocket' if self._responses_websocket_enabled() else 'sse'!r}, "
            if profile.backend == 'codex' else ''
        )
        return (
            'LLM translation run: '
            f'profile_id={str(profile.id)!r}, '
            f'profile_name={str(profile.name)!r}, model={model!r}, '
            f'{transport}'
            f'context={str(pcfg.module.llm_translate_context)!r}, '
            f'history_budget={int(pcfg.module.llm_prior_context_token_budget)}, '
            f'vision={vision_enabled}, '
            f'summary_memory={summary_memory_enabled}, '
            f'overwrite_summary={overwrite_summary}, '
            f'review_translation={bool(profile.review_translation)}, '
            f'adjacent_page_context={bool(profile.use_adjacent_page_context)}, '
            f'google_first_pass={bool(profile.google_first_pass)}, '
            f'{output_limit}'
            f'thinking_setting='
            f'{str(profile.thinking_level or THINKING_AUTO)!r}, '
            f'response_format={response_format!r}, '
            f'prompt_cache={cache_mode!r}'
        )

    def reset_translation_context(self) -> None:
        """Discard project-specific context without unloading the LLM client."""
        self._history_window = None
        self._translation_codex_response = None
        getattr(self, '_pending_visual_summaries', {}).clear()

    def unload_model(self, empty_cache=False):
        self.reset_translation_context()
        return super().unload_model(empty_cache=empty_cache)

    @staticmethod
    def _scaled_page_image(image: np.ndarray) -> np.ndarray:
        height, width = image.shape[:2]
        long_side = max(height, width)
        if long_side <= MAX_PAGE_LONG_SIDE:
            return image
        scale = MAX_PAGE_LONG_SIDE / long_side
        size = (
            max(1, int(round(width * scale))),
            max(1, int(round(height * scale))),
        )
        return cv2.resize(image, size, interpolation=cv2.INTER_AREA)

    def _vision_request_context(
        self,
        project: ProjImgTrans,
        page_key: str,
        profile: LLMProfile,
    ) -> EncodedChatImage:
        """Read, normalize, and freeze one page image before retries."""
        if not profile.support_vision:
            raise RuntimeError(
                f'LLM profile "{profile.name}" does not have vision enabled.'
            )
        image = project.read_img(page_key)
        if image is None or not isinstance(image, np.ndarray) or image.size == 0:
            raise RuntimeError(f'Unable to read page image: {page_key}')
        request_image = self._scaled_page_image(image)
        source_height, source_width = image.shape[:2]
        request_height, request_width = request_image.shape[:2]
        safe_page_key = str(page_key).replace('\r', ' ').replace('\n', ' ')
        detail = str(profile.vision_detail_level or 'None')
        self.logger.debug(
            'LLM vision image preprocessing: '
            f'page={safe_page_key or "-"}, '
            f'source={source_width}x{source_height}, '
            f'request={request_width}x{request_height}, '
            f'resized={request_image.shape[:2] != image.shape[:2]}, '
            f'jpeg_quality={PAGE_IMAGE_JPEG_QUALITY}, detail={detail!r}'
        )
        return encode_chat_image(
            request_image,
            detail=detail,
            jpeg_quality=PAGE_IMAGE_JPEG_QUALITY,
            failure_message=f'Failed to encode page image: {page_key}',
        )

    def translate_textblk_lst(
        self,
        textblk_lst: List[TextBlock],
        *,
        project: Optional[ProjImgTrans] = None,
        page_key: Optional[str] = None,
        full_page: bool = False,
    ) -> None:
        # The shared wrapper skips empty sources; a full page can still supply
        # visual context. Keep block finalization on the normal base path.
        if full_page and not any(
            block.get_text().strip() for block in textblk_lst
        ):
            self.translate(
                [],
                project=project,
                page_key=page_key,
                commit_history_window=True,
            )
        super().translate_textblk_lst(
            textblk_lst,
            project=project,
            page_key=page_key,
            full_page=full_page,
        )

    def translate(
        self,
        text: Optional[Union[str, List[str]]],
        *,
        project: Optional[ProjImgTrans] = None,
        page_key: Optional[str] = None,
        commit_history_window: bool = False,
    ) -> Optional[Union[str, List[str]]]:
        """Translate one request with an immutable project-context snapshot.

        The override mirrors the relevant ``BaseTranslator`` behavior while
        keeping the rendered messages fixed across provider retries. The caller
        decides whether this page-level request may advance the reusable window.

        >>> LLMTranslator('日本語', '简体中文').translate([])
        []
        """
        request_is_empty = text_is_empty(text)
        if not request_is_empty:
            self._require_codex_sign_in()
        if (
            not self._google_refinement_active
            and not request_is_empty
            and self.profile.google_first_pass
        ):
            is_list = isinstance(text, list)
            source = list(text) if is_list else [str(text)]
            drafts = self._google_first_step(source)
            refined = self._refine_google_drafts(
                source,
                drafts,
                project=project,
                page_key=page_key,
                commit_history_window=commit_history_window,
            )
            return refined if is_list else refined[0]
        vision_enabled = bool(pcfg.module.llm_translate_vision)
        summary_memory_enabled = bool(pcfg.module.llm_translate_summary_memory)
        empty_page_summary = (
            text == []
            and commit_history_window
            and vision_enabled
            and summary_memory_enabled
            and project is not None
            and page_key in project.pages
        )
        if request_is_empty and not empty_page_summary:
            return text
        if request_is_empty:
            self._require_codex_sign_in()

        is_list = isinstance(text, List)
        queries = tuple(text) if is_list else (text,)
        source_language = str(self.lang_source)
        target_language = str(self.lang_target)
        profile = self.profile
        project_glossary = ()
        if (
            profile.use_glossary
            and pcfg.module.project_glossary_enabled
            and project is not None
        ):
            glossary_source = (
                getattr(project, 'glossary_workspace', None)
                or getattr(project, 'glossary_service', None)
            )
            if glossary_source is not None:
                try:
                    if hasattr(glossary_source, 'reload_external_changes'):
                        glossary_source.reload_external_changes()
                    else:
                        glossary_source.reload_if_changed()
                    project_glossary = project_prompt_entries(
                        glossary_source,
                        queries,
                        source_language=source_language,
                        target_language=target_language,
                        max_entries=pcfg.module.project_glossary_max_prompt_entries,
                        token_budget=pcfg.module.project_glossary_prompt_token_budget,
                    )
                except Exception as error:
                    self.logger.warning(
                        'Project glossary prompt integration skipped: %s',
                        error,
                    )
        history_enabled = (
            pcfg.module.llm_translate_context == LLMTranslateContext.HISTORY
        )
        history_budget = max(
            0,
            int(pcfg.module.llm_prior_context_token_budget),
        )
        glossary_path = (
            str(pcfg.module.llm_glossary_path or '')
            if profile.use_glossary
            else ''
        )
        glossary_mode = pcfg.module.llm_glossary_mode
        overwrite_existing_summary = summary_memory_enabled and bool(
            pcfg.module.llm_translate_overwrite_summary
        )
        existing_summary: Optional[Dict[str, object]] = None
        if page_key is not None:
            self._pending_visual_summaries.pop(str(page_key), None)
            if summary_memory_enabled and project is not None:
                existing_summary = project.get_llm_visual_summary(
                    str(page_key)
                )
        request_summary = summary_memory_enabled and (
            overwrite_existing_summary or existing_summary is None
        )
        if empty_page_summary and not request_summary:
            return []
        if not self.all_model_loaded():
            self.load_model()
        model = self._text_model(profile)
        array_response = profile.backend == 'codex' or gpt_model_version(model) is not None
        target_language_name = self._translated_lang(target_language)
        prompt_spec = TranslationPromptSpec(
            source_language=self._translated_lang(source_language),
            target_language=target_language_name,
            system_prompt=translation_system_prompt(
                profile.prompt,
                target_language_name,
                history_enabled=history_enabled,
                summary_enabled=request_summary,
                array_response=array_response,
            ),
            summary_enabled=request_summary,
            history_enabled=history_enabled,
            array_response=array_response,
        )
        vision_request = None
        if (
            vision_enabled
            and project is not None
            and page_key is not None
        ):
            vision_request = self._vision_request_context(
                project,
                str(page_key),
                profile,
            )
        request_context = self._snapshot_request_context(
            project,
            page_key,
            profile,
            model=model,
            prompt_spec=prompt_spec,
            source_language=source_language,
            target_language=target_language,
            history_budget=history_budget,
            glossary_path=glossary_path,
            glossary_mode=glossary_mode,
            project_glossary=project_glossary,
            memory_enabled=summary_memory_enabled,
            ignore_current_summary=(
                overwrite_existing_summary and existing_summary is not None
            ),
        )
        text_trans = self._translate(
            queries,
            profile=profile,
            prompt_spec=prompt_spec,
            request_context=request_context,
            page_key=page_key,
            commit_history_window=commit_history_window,
            vision_request=vision_request,
            summary_expected_record=existing_summary,
        )
        if text_trans is None:
            text_trans = [''] * len(text) if is_list else ''
        elif not is_list:
            text_trans = text_trans[0]

        if is_list and not empty_page_summary:
            try:
                assert len(text_trans) == len(text)
            except Exception:
                LOGGER.error(
                    'This translator seems to messed up the translation which resulted in inconsistent translated line count.\n '
                    'Set concate_text to False or change textblk_break in the source code may solve the problem.'
                )
                raise
        return text_trans

    def on_page_translation_finished(
        self,
        project: ProjImgTrans,
        page_key: str,
    ) -> None:
        """Commit generated context after a finalized full page."""
        pending_summary = self._pending_visual_summaries.pop(
            str(page_key),
            None,
        )
        if page_key not in project.pages:
            return
        if pending_summary is not None:
            expected_record, record = pending_summary
            try:
                # User edits made while the request was in flight always win.
                if project.get_llm_visual_summary(page_key) == expected_record:
                    project.set_llm_visual_summary(page_key, record)
                    if expected_record is not None:
                        logged_page_key = str(page_key).replace(
                            '\r', ' '
                        ).replace('\n', ' ')
                        self.logger.info(
                            'LLM page summary overwritten: page=%s',
                            logged_page_key or '-',
                        )
            except Exception as error:
                # Translation is already final; optional summary persistence
                # must not turn a successful page into a failed pipeline stage.
                self.logger.warning(
                    'Unable to save LLM page summary for %s: %s',
                    page_key,
                    error,
                )

        if pcfg.module.llm_translate_summary_memory:
            self._compact_last_page_memory(project, page_key)

    def delay(self) -> float:
        return self.get_param_value('delay')

    def _translated_lang(self, lang: str) -> str:
        return self.lang_map.get(lang, lang)

    def _persist_memory_checkpoint(
        self,
        project: ProjImgTrans,
        memory: MemoryCheckpoint,
    ) -> None:
        """Copy a successful compaction result into project-owned state."""
        project.set_llm_compact_memory({
            'version': LLM_COMPACT_MEMORY_VERSION,
            'text': memory.text,
            'covered_pages': list(memory.covered_page_keys),
        })

    def _compact_last_page_memory(
        self,
        project: ProjImgTrans,
        page_key: str,
    ) -> None:
        """Compact remaining summaries after the project's last page.

        >>> translator = LLMTranslator.__new__(LLMTranslator)
        >>> translator._compact_last_page_memory(ProjImgTrans(), '001.png') is None
        True
        """
        if (
            not project.pages
            or next(reversed(project.pages), None) != page_key
        ):
            return

        profile = self.profile
        model = self._text_model(profile)
        previous_record = project.get_llm_compact_memory()
        previous = memory_checkpoint(previous_record, model)
        covered = set(previous.covered_page_keys if previous else ())
        summaries = tuple(
            summary
            for summary in snapshot_page_summaries(project, page_key)
            if summary.page_key not in covered
        )
        safe_page_key = str(page_key).replace('\r', ' ').replace('\n', ' ')
        if not summaries:
            self.logger.debug(
                'LLM memory compaction skipped: reason=last-page, '
                f'page={safe_page_key or "-"}, uncovered_summaries=0'
            )
            return

        self.logger.info(
            'LLM memory compaction triggered: reason=last-page, '
            f'page={safe_page_key or "-"}, '
            f'uncovered_summaries={len(summaries)}'
        )
        candidate = self._compact_summary_batch(
            previous=previous,
            summaries=summaries,
            profile=profile,
            model=model,
            target_language=self._translated_lang(str(self.lang_target)),
        )
        if candidate is None or candidate == previous:
            return

        inputs_unchanged = all(
            saved_page_summary_text(project, summary.page_key) == summary.text
            for summary in summaries
        )
        if (
            project.get_llm_compact_memory() != previous_record
            or not inputs_unchanged
        ):
            self.logger.warning(
                'LLM context changed during last-page memory compaction; '
                'leaving the latest project memory unchanged.'
            )
            return
        self._persist_memory_checkpoint(project, candidate)

    def _snapshot_request_context(
        self,
        project: Optional[ProjImgTrans],
        page_key: Optional[str],
        profile: LLMProfile,
        *,
        prompt_spec: TranslationPromptSpec,
        source_language: str,
        target_language: str,
        history_budget: int,
        glossary_path: str,
        glossary_mode: str,
        memory_enabled: bool,
        ignore_current_summary: bool = False,
        model: str,
        project_glossary: Tuple[ContextGlossaryEntry, ...] = (),
        allow_compaction: bool = True,
    ) -> Optional[RequestContext]:
        """Freeze user-owned context and eligible page history for one request.

        The returned messages remain immutable across ordinary provider retries;
        the runtime window is only a cache optimization over authoritative project
        state.

        >>> translator = LLMTranslator.__new__(LLMTranslator)
        >>> translator._history_window = None
        >>> translator._history_window is None
        True
        """
        use_history = prompt_spec.history_enabled
        # Saved context remains available even when this request needs no new summary.
        memory_record = (
            project.get_llm_compact_memory()
            if memory_enabled and project is not None
            else None
        )
        memory = (
            memory_checkpoint(memory_record, model)
            if memory_enabled
            else None
        )
        saved_summaries = (
            snapshot_page_summaries(project, str(page_key))
            if memory_enabled and page_key is not None
            else ()
        )
        adjacent_pages = (
            snapshot_adjacent_page_context(project, str(page_key))
            if profile.use_adjacent_page_context and page_key is not None
            else ()
        )
        if ignore_current_summary:
            saved_summaries = tuple(
                summary
                for summary in saved_summaries
                if summary.page_key != str(page_key)
            )
        current_summaries = tuple(
            summary
            for summary in saved_summaries
            if summary.page_key == str(page_key)
        )
        current_summary_tokens = page_summary_context_token_count(
            current_summaries,
            model,
        )
        if (
            not use_history
            and not glossary_path
            and not project_glossary
            and memory is None
            and not saved_summaries
            and not adjacent_pages
        ):
            # Preserve the legacy prompt shape when all optional context is off.
            self._history_window = None
            disabled_diagnostic = ContextDiagnostic(
                page_key=str(page_key or ''),
                action=ContextAction.DISABLED,
                page_count=0,
                token_count=0,
                token_budget=history_budget,
            )
            self.logger.debug(str(disabled_diagnostic))
            return None

        glossary = merge_prompt_entries(
            project_glossary,
            load_glossary(glossary_path),
        )
        if not use_history:
            # A glossary can operate alone, but must not retain a stale history window.
            self._history_window = None
        history = ()
        window_key = None
        diagnostic = ContextDiagnostic(
            page_key=str(page_key or ''),
            action=(
                ContextAction.DISABLED
                if not use_history
                else ContextAction.EMPTY
            ),
            page_count=0,
            token_count=current_summary_tokens,
            token_budget=history_budget,
            rebuild_reason=(
                ContextReason.HISTORY_DISABLED
                if not use_history
                else ContextReason.MISSING_PROJECT_PAGE
            ),
        )
        if use_history and project is not None and page_key is not None:
            # A reload gets a new identity even at the same path; the remaining
            # fields define how the reusable history window is rendered or sized.
            window_key = HistoryWindowKey(
                load_identity=project.load_identity,
                settings=(
                    ('source_language', source_language),
                    ('model', str(model)),
                    ('system_prompt', prompt_spec.system_prompt),
                    ('token_budget', int(history_budget)),
                    ('memory_enabled', memory_enabled),
                    (
                        'memory_signature',
                        memory_window_signature(memory),
                    ),
                ),
            )
            rebuild_reason = window_rebuild_reason(
                self._history_window,
                project,
                str(page_key),
                window_key,
            )
            # The current translation run owns its original replies. Postprocessing
            # and scene layout may rewrite saved translations between requests.
            # Reuse the existing bounded window, scoped by the pipeline stop event.
            run_pages: Dict[str, RenderedHistoryPage] = {}
            if (
                self.stop_event is not None
                and self._history_window is not None
                and self._history_window.key.load_identity is window_key.load_identity
            ):
                candidates = self._history_window.history
                if self._history_window.last_response is not None:
                    candidates += (self._history_window.last_response,)
                run_pages = {
                    page.page_key: page for page in candidates
                    if page.response_run is self.stop_event
                }

            def render_page(page: HistoryPage) -> RenderedHistoryPage:
                original = run_pages.get(page.page_key)
                if (original is not None and original.snapshot == page
                        and self._history_window.key == window_key):
                    return original
                rendered = render_history_page(page, model, prompt_spec)
                if original is not None and original.snapshot.sources == page.sources:
                    # Summary edits need fresh messages, but the translation text
                    # still belongs to the original response from this run.
                    rendered = replace(rendered, response_run=original.response_run)
                return rendered

            previous_page = None
            if rebuild_reason is None:
                # Recheck eligibility, sources and summaries; same-run translations
                # come from the original responses rather than the displayed text.
                fresh_retained = tuple(
                    self._snapshot_history_page(
                        project,
                        page.page_key,
                        target_language,
                        summary_enabled=memory_enabled,
                        run_page=run_pages.get(page.page_key),
                    )
                    for page in self._history_window.history
                )
                if any(
                    fresh != rendered.snapshot
                    for fresh, rendered in zip(
                        fresh_retained,
                        self._history_window.history,
                    )
                ):
                    rebuild_reason = ContextReason.SNAPSHOT_CHANGED
                else:
                    # Only an adjacent page that finished successfully may extend the window.
                    previous_page = self._snapshot_history_page(
                        project,
                        self._history_window.request_page_key,
                        target_language,
                        summary_enabled=memory_enabled,
                        run_page=run_pages.get(self._history_window.request_page_key),
                    )
                    if previous_page is None:
                        rebuild_reason = ContextReason.PREVIOUS_INCOMPLETE
            history, diagnostic = eligible_history_for_request(
                window=self._history_window,
                project=project,
                page_key=str(page_key),
                previous_page=previous_page,
                token_budget=history_budget,
                rebuild_reason=rebuild_reason,
                snapshot_page=lambda candidate_key: self._snapshot_history_page(
                    project,
                    candidate_key,
                    target_language,
                    summary_enabled=memory_enabled,
                    run_page=run_pages.get(candidate_key),
                ),
                render_page=render_page,
                reserved_tokens=current_summary_tokens,
            )

        missing_history_summaries = tuple(
            page.page_key
            for page in history
            if memory_enabled and not page.snapshot.summary
        )
        if missing_history_summaries:
            self.logger.debug(
                'LLM history summary policy: '
                f'pages_without_summary={missing_history_summaries!r}; '
                'no saved page summary is available.'
            )

        # Retired summaries stay saved, but must not refill the prompt after
        # successful compaction. The current page's summary remains required.
        covered_pages = set(memory.covered_page_keys if memory else ())
        required_page_key = str(page_key) if page_key is not None else None
        uncompacted_summaries = tuple(
            summary for summary in saved_summaries
            if summary.page_key == required_page_key
            or summary.page_key not in covered_pages
        )
        represented_summary_pages = {
            page.page_key
            for page in history
            if page.snapshot.summary
        }
        summary_candidates = tuple(
            summary
            for summary in uncompacted_summaries
            if summary.page_key not in represented_summary_pages
        )
        history_token_count = sum(page.token_count for page in history)
        evicting_context = diagnostic.action == ContextAction.EVICT
        retained_keys = {page.page_key for page in history}
        evicted_keys = {
            page.page_key for page in self._history_window.history
            if page.page_key not in retained_keys
        } if evicting_context and self._history_window is not None else set()
        if (
            not evicting_context
            and len(summary_candidates) > len(current_summaries)
            and history_token_count + page_summary_context_token_count(
                summary_candidates, model,
            ) > history_budget
        ):
            # Saved summaries can overflow while bilingual history still fits,
            # including on rebuild. Retire both against the same low-water target.
            evicting_context = True
            history_list = list(history)
            low_water = int(history_budget * HISTORY_LOW_WATER_RATIO)
            evicted = 0
            # Preserve the newest indivisible page, including a pending append.
            while len(history_list) > 1 and (
                history_token_count + current_summary_tokens > low_water
            ):
                retired = history_list.pop(0)
                history_token_count -= retired.token_count
                evicted_keys.add(retired.page_key)
                evicted += 1
            history = tuple(history_list)
            represented_summary_pages.difference_update(evicted_keys)
            summary_candidates = tuple(
                summary for summary in uncompacted_summaries
                if summary.page_key not in represented_summary_pages
            )
            diagnostic = replace(
                diagnostic,
                action=ContextAction.EVICT,
                page_count=len(history),
                evicted=diagnostic.evicted + evicted,
                rebuild_reason=diagnostic.rebuild_reason if use_history else None,
            )
        context_limit = (
            int(history_budget * HISTORY_LOW_WATER_RATIO)
            if evicting_context
            else history_budget
        )
        summary_budget = max(
            0,
            context_limit - history_token_count,
        )
        page_summaries = fit_page_summaries(
            tuple(
                summary for summary in summary_candidates
                if summary.page_key not in evicted_keys
            ),
            model,
            summary_budget,
            required_page_key=required_page_key,
        )
        compaction_summaries = ()
        if evicting_context and memory_enabled:
            selected_keys = {summary.page_key for summary in page_summaries}
            compaction_summaries = tuple(
                summary for summary in summary_candidates
                if summary.page_key not in selected_keys
                and summary.page_key != required_page_key
            )
            if compaction_summaries:
                diagnostic = replace(
                    diagnostic,
                    summaries_evicted=len(compaction_summaries),
                )

        if compaction_summaries and allow_compaction:
            # Selection above is only a plan. Complete compaction before sending
            # reduced context; a failure leaves the committed window unchanged.
            previous_memory = memory
            candidate_memory = self._compact_summary_batch(
                previous=memory,
                summaries=compaction_summaries,
                profile=profile,
                model=model,
                target_language=prompt_spec.target_language,
            )
            if (
                candidate_memory != previous_memory
                and candidate_memory is not None
            ):
                inputs_unchanged = project is not None and all(
                    saved_page_summary_text(project, summary.page_key)
                    == summary.text
                    for summary in compaction_summaries
                )
                if (
                    project.get_llm_compact_memory() != memory_record
                    or not inputs_unchanged
                ):
                    self.logger.warning(
                        'LLM context changed during memory compaction; using '
                        'the latest project context.'
                    )
                    return self._snapshot_request_context(
                        project,
                        page_key,
                        profile,
                        prompt_spec=prompt_spec,
                        source_language=source_language,
                        target_language=target_language,
                        history_budget=history_budget,
                        glossary_path=glossary_path,
                        glossary_mode=glossary_mode,
                        project_glossary=project_glossary,
                        memory_enabled=memory_enabled,
                        ignore_current_summary=ignore_current_summary,
                        model=model,
                        allow_compaction=False,
                    )
                self._persist_memory_checkpoint(project, candidate_memory)
                memory = candidate_memory
                # Memory is outside the history/summary budget; compaction
                # changes the prefix identity without displacing selected pages.
                if window_key is not None:
                    window_key = replace(
                        window_key,
                        settings=tuple(
                            (
                                name,
                                memory_window_signature(memory),
                            )
                            if name == 'memory_signature'
                            else (name, value)
                            for name, value in window_key.settings
                        ),
                    )
        summary_token_count = page_summary_context_token_count(
            page_summaries,
            model,
        )
        diagnostic = replace(
            diagnostic,
            token_count=history_token_count + summary_token_count,
        )

        self.logger.debug(
            '%s, memory_tokens=%d',
            diagnostic,
            memory.token_count if memory is not None else 0,
        )
        return RequestContext(
            history=history,
            glossary=glossary,
            glossary_mode=glossary_mode,
            history_budget=int(history_budget),
            window_key=window_key,
            request_page_key=str(page_key) if page_key is not None else None,
            diagnostic=diagnostic,
            memory=memory,
            page_summaries=page_summaries,
            summary_token_count=summary_token_count,
            current_summary_token_count=current_summary_tokens,
            adjacent_pages=adjacent_pages,
        )

    def _snapshot_history_page(
        self,
        project: Optional[ProjImgTrans],
        page_key: str,
        target_language: str,
        *,
        summary_enabled: bool = False,
        run_page: Optional[RenderedHistoryPage] = None,
    ) -> Optional[HistoryPage]:
        """Copy one eligible page without retaining its mutable text blocks.

        A same-run response supplies its original translations while the project
        still owns eligibility, sources and saved summaries.

        >>> LLMTranslator.__new__(LLMTranslator)._snapshot_history_page(
        ...     None, '001.png', 'English') is None
        True
        """
        if project is None or page_key not in project.pages:
            return None
        info = project._image_info.get(page_key, {})
        if not isinstance(info, dict) or not (
            int(info.get('finish_code', 0)) & RunStatus.FIN_TRANSLATE
        ):
            return None
        # Missing target metadata is intentionally compatible with old projects.
        if (
            'translation_target' in info
            and info['translation_target'] != target_language
        ):
            return None

        # Keep sources and translations on the same membership during UI saves.
        blocks = project.pages[page_key][:]
        non_empty_ids, sources, _ = BaseTranslator._prepare_textblock_sources(self, blocks)
        sources = tuple(sources)
        original_page = run_page.snapshot if run_page is not None else None
        translations = (
            original_page.translations
            if original_page is not None and original_page.sources == sources
            else tuple(str(getattr(blocks[index], 'translation', '') or '') for index in non_empty_ids)
        )
        if any(not translation.strip() for translation in translations):
            # Page chunks are indivisible; never seed a partially translated page.
            return None
        summary = (
            saved_page_summary_text(project, page_key) if summary_enabled else ''
        )
        if not translations and not summary:
            return None
        return HistoryPage(
            page_key=str(page_key),
            sources=sources,
            translations=translations,
            summary=summary,
        )

    def _compact_summary_batch(
        self,
        *,
        previous: Optional[MemoryCheckpoint],
        summaries: Tuple[PageSummary, ...],
        profile: LLMProfile,
        model: str,
        target_language: str,
    ) -> Optional[MemoryCheckpoint]:
        existing_coverage = set(
            previous.covered_page_keys if previous else ()
        )
        # Summary and memory text are independently user-owned. Coverage avoids
        # repeating automatic compaction; edits never invalidate either record.
        candidates = tuple(
            summary
            for summary in summaries
            if summary.text and summary.page_key not in existing_coverage
        )
        if not candidates:
            return previous

        covered = list(previous.covered_page_keys if previous else ())
        for page in candidates:
            if page.page_key not in existing_coverage:
                covered.append(page.page_key)
                existing_coverage.add(page.page_key)
        covered_page_keys = tuple(covered)
        messages = memory_compaction_messages(
            previous,
            candidates,
            target_language,
        )
        # Compaction is always a text request, independently of Vision.
        api_args = self._api_args(profile, messages)
        api_args.pop('response_format')
        request_kwargs = {}
        if profile.backend == 'codex':
            from ..codex import CodexTurnState
            request_kwargs['codex_turn'] = CodexTurnState()
        attempts = max(1, int(self.get_param_value('retry attempts')))
        for attempt in range(1, attempts + 1):
            if self.stop_event is not None and self.stop_event.is_set():
                raise LLMRequestStopped()
            try:
                result = self.request_chat_completion(profile, api_args, **request_kwargs)
                self._log_token_usage(result, page_key='memory-compaction')
                memory_text = result.content.strip()
                if not memory_text:
                    raise ValueError('Memory compaction returned no memory text.')
                break
            except (LLMUserActionRequiredError, LLMRequestStopped):
                raise
            except Exception as error:
                if attempt >= attempts:
                    raise LLMMemoryCompactionError(
                        profile.id,
                        profile.name,
                        attempts,
                        str(error),
                    ) from error
                self.logger.warning(
                    'LLM memory compaction failed due to %s. Attempt: %s',
                    error,
                    attempt,
                )
                self._wait(self.get_param_value('retry timeout'))
        memory_message = [{
            'role': 'system',
            'content': memory_message_content(memory_text),
        }]
        token_count = messages_token_count(memory_message, model)
        return MemoryCheckpoint(
            text=memory_text,
            covered_page_keys=covered_page_keys,
            token_count=token_count,
        )

    def build_copy_prompt(self, src_list: List[str]) -> str:
        profile = self.profile
        glossary_path = (
            str(pcfg.module.llm_glossary_path or '')
            if profile.use_glossary
            else ''
        )
        glossary_mode = pcfg.module.llm_glossary_mode
        glossary = load_glossary(glossary_path)
        selected_glossary = select_glossary(
            glossary,
            src_list,
            glossary_mode,
        ) if glossary else ()
        return render_user_prompt(
            tuple(src_list),
            self._translated_lang(self.lang_source),
            self._translated_lang(self.lang_target),
            selected_glossary,
        ).strip()

    def _api_args(
        self,
        profile: LLMProfile,
        messages: List[Dict],
        expected_translations: int = 1,
        *,
        summary_enabled: bool = False,
    ) -> Dict:
        model = self._text_model(profile)
        gpt_version = gpt_model_version(model)
        api_args = {
            "model": model,
            "messages": messages,
        }
        api_args.update(openai_chat_completion_args(profile, model))
        if _uses_explicit_cache(profile):
            api_args['messages'] = translation_cache_messages(messages)
            # The subscription endpoint rejects both public API cache controls;
            # retain its implicit cache and original instruction mapping.
            # extra_body carries the API fields through the installed SDK.
            api_args.setdefault('extra_body', {})['prompt_cache_options'] = {
                'mode': 'explicit', 'ttl': '30m',
            }
        api_args["response_format"] = openai_json_response_format(
            profile,
            'translation_response',
            (
                translation_json_schema(
                    expected_translations,
                    summary_enabled=summary_enabled,
                    array_response=profile.backend == 'codex' or gpt_version is not None,
                )
                if profile.json_schema_response_format
                else {}
            ),
        )

        for penalty, api_key in (
            (profile.frequency_penalty, 'frequency_penalty'),
            (profile.presence_penalty, 'presence_penalty'),
        ):
            penalty = float(penalty or 0.0)
            if penalty > 0:
                api_args[api_key] = penalty

        return api_args

    def _log_token_usage(
        self,
        completion: LLMChatResult,
        *,
        page_key: Optional[str] = None,
        attempt: Optional[int] = None,
    ) -> None:
        summary = format_completion_token_usage(completion)
        diagnostics = format_prompt_cache_diagnostics(completion.prompt_cache_diagnostics)
        summary = ', '.join(part for part in (
            summary, f'prompt_cache_diagnostics={diagnostics}',
        ) if part)
        finish_reason = str(completion.finish_reason or '').replace(
            '\r', ' '
        ).replace('\n', ' ')
        if finish_reason:
            summary = ', '.join(
                part for part in (summary, f'finish_reason={finish_reason}')
                if part
            )
        details = []
        if page_key is not None:
            safe_page_key = str(page_key).replace('\r', ' ').replace('\n', ' ')
            details.append(f'page={safe_page_key or "-"}')
        if attempt is not None:
            details.append(f'attempt={attempt}')
        details.append(summary)
        self.logger.debug(f'LLM token usage: {", ".join(details)}')

    def _request_translation(
        self,
        profile: LLMProfile,
        messages: List[Dict],
        *,
        expected_translations: int = 1,
        usage_page_key=None,
        usage_attempt: Optional[int] = None,
        summary_enabled: bool = False,
        codex_turn: Optional['CodexTurnState'] = None,
    ) -> str:
        request_kwargs = {'codex_turn': codex_turn} if codex_turn is not None else {}
        try:
            result = self.request_chat_completion(
                profile,
                self._api_args(
                    profile,
                    messages,
                    expected_translations,
                    summary_enabled=summary_enabled,
                ),
                **request_kwargs,
            )
        except LLMChatRequestError as error:
            if is_context_length_error(error.provider_error):
                raise ContextLengthError(str(error)) from error.provider_error
            raise

        self._log_token_usage(
            result,
            page_key=usage_page_key,
            attempt=usage_attempt,
        )
        if profile.backend == 'codex':
            self._translation_codex_response = result
        return result.content

    def _review_translations(
        self,
        profile: LLMProfile,
        translation_messages: List[Dict],
        draft: ParsedTranslation,
        *,
        queries: Tuple[str, ...],
        prompt_spec: TranslationPromptSpec,
        image_part: Optional[Dict],
        usage_page_key: Optional[str],
    ) -> Tuple[ParsedTranslation, Optional[LLMChatResult]]:
        """Review one parsed draft without committing a second history page."""

        review_run = self.stop_event
        draft_response = render_assistant_response(
            draft.translations, array_response=prompt_spec.array_response,
        )
        retry_attempt = 0
        provider_attempt = 0
        codex_turn = None
        if profile.backend == 'codex':
            from ..codex import CodexTurnState
            codex_turn = CodexTurnState()
        while True:
            self._check_request_current(review_run)
            messages = assemble_translation_review_request(
                translation_messages,
                draft_response,
                profile_prompt=profile.prompt,
                target_language=prompt_spec.target_language,
                array_response=prompt_spec.array_response,
            )
            try:
                provider_attempt += 1
                self._translation_codex_response = None
                raw_response = self._request_translation(
                    profile,
                    messages,
                    expected_translations=len(queries),
                    usage_page_key=(
                        f'{usage_page_key} [review]'
                        if usage_page_key is not None
                        else 'review'
                    ),
                    usage_attempt=provider_attempt,
                    codex_turn=codex_turn,
                )
                codex_response = self._translation_codex_response
                self._translation_codex_response = None
                parsed = parse_translation_response(
                    raw_response,
                    len(queries),
                    array_response=prompt_spec.array_response,
                )
                return replace(draft, translations=parsed.translations), codex_response
            except LLMOutputLimitError:
                self._check_request_current(review_run)
                # Summaries, adjacent pages and matching terms can be embedded
                # in the current user message. Rebuild it from the frozen input.
                minimal_messages, _ = assemble_translation_request(
                    queries, prompt_spec=prompt_spec, image_part=image_part,
                )
                if translation_messages == minimal_messages:
                    self.logger.warning(
                        'LLM review reached its output limit for %s with only '
                        'the current input and draft. Using the validated first translation.',
                        usage_page_key or '-',
                    )
                    return draft, None
                translation_messages = minimal_messages
                self.logger.warning(
                    'LLM review reached its output limit for %s. Retrying '
                    'with only the current input and draft.', usage_page_key or '-',
                )
            except ContextLengthError:
                if len(translation_messages) > 2:
                    translation_messages = [translation_messages[0], translation_messages[-1]]
                    self.logger.debug(
                        'LLM translation review exceeded context; retrying '
                        'without optional prior-page context.'
                    )
                    continue
                raise
            except (LLMUserActionRequiredError, LLMRequestStopped):
                raise
            except Exception as error:
                retry_attempt += 1
                if retry_attempt >= self.get_param_value('retry attempts'):
                    self.logger.error('LLM translation review failed: %s', error)
                    raise
                self.logger.warning(
                    'LLM translation review failed due to %s. Attempt: %s',
                    error,
                    retry_attempt,
                )
                self._wait(self.get_param_value('retry timeout'))

    def _translate(
        self,
        src_list: Sequence[str],
        *,
        prompt_spec: TranslationPromptSpec,
        profile: Optional[LLMProfile] = None,
        request_context: Optional[RequestContext] = None,
        page_key: Optional[str] = None,
        commit_history_window: bool = True,
        vision_request: Optional[EncodedChatImage] = None,
        summary_expected_record: Optional[Dict[str, object]] = None,
    ) -> List[str]:
        """Translate with ordinary retries and optional-context recovery.

        Context recovery never truncates the current input or glossary, and a
        requested window commit occurs only after the response parses successfully.

        >>> spec = TranslationPromptSpec('Japanese', 'English', 'system', False)
        >>> LLMTranslator.__new__(LLMTranslator)._translate(
        ...     [], prompt_spec=spec)
        []
        """
        queries = tuple(src_list)
        if not queries and not (
            prompt_spec.summary_enabled and vision_request is not None
        ):
            return []
        response_run = self.stop_event
        if profile is None:
            profile = self.profile
        summary_enabled = prompt_spec.summary_enabled
        usage_page_key = (
            request_context.request_page_key
            if request_context is not None
            and request_context.request_page_key is not None
            else page_key
        )
        image_part = vision_request.image_part() if vision_request is not None else None
        messages, prompt = assemble_translation_request(
            queries,
            prompt_spec=prompt_spec,
            request_context=request_context,
            codex_replay=profile.backend == 'codex',
            image_part=image_part,
        )
        retry_attempt = 0
        provider_attempt = 0
        active_context = request_context
        has_optional_summaries = bool(
            active_context is not None
            and any(
                summary.page_key != active_context.request_page_key
                for summary in active_context.page_summaries
            )
        )
        recovery_limit = (
            len(active_context.history)
            + int(has_optional_summaries)
            if active_context is not None
            else 0
        )
        recovery_attempts = 0
        codex_turn = None
        if profile.backend == 'codex':
            from ..codex import CodexTurnState
            codex_turn = CodexTurnState()
        while True:
            if self.stop_event is not None and self.stop_event.is_set():
                raise LLMRequestStopped()
            try:
                provider_attempt += 1
                request_kwargs = {
                    'expected_translations': len(queries),
                    'usage_page_key': usage_page_key,
                    'usage_attempt': provider_attempt,
                }
                if summary_enabled:
                    request_kwargs['summary_enabled'] = summary_enabled
                if codex_turn is not None:
                    request_kwargs['codex_turn'] = codex_turn
                self._translation_codex_response = None
                raw_response = self._request_translation(
                    profile,
                    messages,
                    **request_kwargs,
                )
                codex_response = self._translation_codex_response
                self._translation_codex_response = None
                try:
                    parsed = parse_translation_response(
                        raw_response,
                        len(queries),
                        array_response=prompt_spec.array_response,
                    )
                except Exception:
                    safe_page_key = str(usage_page_key or '-').replace(
                        '\r', ' '
                    ).replace('\n', ' ')
                    self.logger.debug(
                        'LLM invalid translation response: '
                        f'page={safe_page_key}, attempt={provider_attempt}, '
                        f'chars={len(raw_response)}, content={raw_response!r}'
                    )
                    raise
                successful_context = active_context
                break
            except ContextLengthError as error:
                # Provider tokenization can exceed our estimate; remove optional
                # summaries, then whole history pages, without consuming retries.
                if recovery_attempts >= recovery_limit:
                    raise
                recovered_context = recover_context_length(active_context)
                if recovered_context is None:
                    raise
                safe_error = str(error).replace('\r', ' ').replace('\n', ' ')
                self.logger.debug(
                    'LLM context-length recovery: '
                    f'provider_attempt={provider_attempt}, '
                    f'trigger={safe_error!r}, '
                    f'{recovered_context.diagnostic}; retrying with reduced '
                    'optional context without consuming the retry budget.'
                )
                recovery_attempts += 1
                active_context = recovered_context
                messages, prompt = assemble_translation_request(
                    queries,
                    prompt_spec=prompt_spec,
                    request_context=active_context,
                    codex_replay=profile.backend == 'codex',
                    image_part=image_part,
                )
                continue
            except LLMOutputLimitError as error:
                # A provider can consume its output allowance while reasoning.
                # First discard accumulated project context, then the glossary
                # if the provider also exhausts the reduced request. Each step
                # removes real input, so recovery is bounded without a counter.
                recovered_context = recover_output_limit(active_context)
                if recovered_context is None:
                    raise
                safe_error = str(error).replace('\r', ' ').replace('\n', ' ')
                retained_context = (
                    'glossary and current input'
                    if recovered_context.glossary
                    else 'current input only'
                )
                self.logger.warning(
                    'LLM output-limit recovery: provider_attempt=%s, '
                    'trigger=%r; retrying with %s.',
                    provider_attempt,
                    safe_error,
                    retained_context,
                )
                self._history_window = None
                self._translation_codex_response = None
                active_context = recovered_context
                messages, prompt = assemble_translation_request(
                    queries,
                    prompt_spec=prompt_spec,
                    request_context=active_context,
                    codex_replay=profile.backend == 'codex',
                    image_part=image_part,
                )
                continue
            except (LLMUserActionRequiredError, LLMRequestStopped):
                raise
            except Exception as e:
                if isinstance(e, InvalidNumTranslations):
                    self.logger.error(f"Failed to parse matching translation count for prompt:\n{prompt}\n{e}")
                retry_attempt += 1
                if retry_attempt >= self.get_param_value('retry attempts'):
                    self.logger.error(f"LLM translation failed: {e}")
                    self.logger.debug(traceback.format_exc())
                    raise
                self.logger.warning(f"LLM translation failed due to {e}. Attempt: {retry_attempt}")
                self._wait(self.get_param_value('retry timeout'))

        if profile.review_translation and queries:
            parsed, review_codex_response = self._review_translations(
                profile,
                messages,
                parsed,
                queries=queries,
                prompt_spec=prompt_spec,
                image_part=image_part,
                usage_page_key=usage_page_key,
            )
            if review_codex_response is not None:
                codex_response = review_codex_response

        if (
            commit_history_window
            and page_key is not None
            and summary_enabled
            and parsed.page_summary
        ):
            self._pending_visual_summaries[str(page_key)] = (
                summary_expected_record,
                {
                    'version': LLM_VISUAL_SUMMARY_VERSION,
                    'text': parsed.page_summary,
                },
            )
        elif (
            commit_history_window
            and page_key is not None
            and summary_enabled
            and not parsed.page_summary
        ):
            safe_page_key = str(page_key).replace('\r', ' ').replace('\n', ' ')
            self.logger.debug(
                'LLM accepted translations without a usable page summary: '
                f'page={safe_page_key or "-"}, attempt={provider_attempt}, '
                'decision=accept-translations-leave-summary-unchanged, '
                'reason=page_summary-missing-non-string-or-blank, '
                f'chars={len(raw_response)}, content={raw_response!r}'
            )
            self.logger.warning(
                'LLM translation returned no usable page summary for %s; '
                'the saved summary was left unchanged.',
                page_key,
            )

        # Keep eviction/growth speculative until every response parsed successfully.
        if (
            commit_history_window
            and successful_context is not None
            and successful_context.window_key is not None
            and successful_context.request_page_key is not None
        ):
            last_response = None
            if response_run is not None:
                # Original text owns history within this run; project completion,
                # sources and summaries are still validated on the next request.
                last_response = replace(
                    render_history_page(HistoryPage(
                        successful_context.request_page_key, queries, parsed.translations,
                        parsed.page_summary if summary_enabled else '',
                    ), self._text_model(profile), prompt_spec),
                    codex_response=codex_response,
                    response_run=response_run,
                )
            self._history_window = HistoryWindow(
                key=successful_context.window_key,
                request_page_key=successful_context.request_page_key,
                history=successful_context.history,
                token_count=sum(
                    page.token_count for page in successful_context.history
                ),
                last_response=last_response,
            )
        return list(parsed.translations)
