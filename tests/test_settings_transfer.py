import json
import os
import tempfile
import unittest

from ballontranslator.utils.config import ModuleConfig, ProgramConfig
from ballontranslator.utils.llm_profiles import default_profile, profile_by_id
from ballontranslator.utils.settings_transfer import (
    SETTINGS_EXPORT_FORMAT,
    config_from_settings_payload,
    read_json_file,
    settings_export_payload,
    write_json_file,
)


class SettingsTransferTests(unittest.TestCase):
    def test_safe_export_omits_api_keys_and_preserves_local_key_on_import(self):
        profile = default_profile('OpenAI')
        profile.api_key = 'sk-local'
        current = ProgramConfig(module=ModuleConfig(
            llm_profiles=[profile],
            translator_llm_id=profile.id,
        ))

        payload = settings_export_payload(current)
        imported = config_from_settings_payload(payload, current_config=current)

        raw_profile = payload['settings']['module']['llm_profiles'][0]
        self.assertNotIn('api_key', raw_profile)
        restored = profile_by_id(imported.module.llm_profiles, profile.id)
        self.assertEqual(restored.api_key, 'sk-local')

    def test_explicit_secret_export_roundtrips_portable_key(self):
        profile = default_profile('OpenAI')
        profile.api_key = 'sk-portable'
        current = ProgramConfig(module=ModuleConfig(llm_profiles=[profile]))

        payload = settings_export_payload(current, include_api_keys=True)
        imported = config_from_settings_payload(payload)

        self.assertEqual(payload['format'], SETTINGS_EXPORT_FORMAT)
        restored = profile_by_id(imported.module.llm_profiles, profile.id)
        self.assertTrue(restored.api_key)

    def test_safe_export_omits_and_restores_module_credentials(self):
        current = ProgramConfig()
        current.module.translator_params = {
            'example': {
                'api_key': 'translator-secret',
                'password': 'translator-password',
                'max_tokens': 4096,
            },
        }

        payload = settings_export_payload(current)
        exported = payload['settings']['module']['translator_params']['example']
        self.assertNotIn('api_key', exported)
        self.assertNotIn('password', exported)
        self.assertEqual(exported['max_tokens'], 4096)

        imported = config_from_settings_payload(payload, current_config=current)
        restored = imported.module.translator_params['example']
        self.assertEqual(restored['api_key'], 'translator-secret')
        self.assertEqual(restored['password'], 'translator-password')

    def test_invalid_or_partial_settings_exports_are_rejected(self):
        for payload in (
            {},
            {'format': 'unknown', 'settings': {}},
            {'format': SETTINGS_EXPORT_FORMAT, 'settings': {}},
            {'format': SETTINGS_EXPORT_FORMAT, 'settings': {'module': {}}},
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    config_from_settings_payload(payload)

    def test_json_file_writer_publishes_readable_export(self):
        payload = settings_export_payload(ProgramConfig())
        with tempfile.TemporaryDirectory(dir=os.environ.get('TEMP')) as directory:
            path = os.path.join(directory, 'settings.json')

            write_json_file(path, payload)

            self.assertEqual(read_json_file(path), json.loads(json.dumps(payload)))
            self.assertFalse(any(
                name.endswith('.tmp') for name in os.listdir(directory)
            ))


if __name__ == '__main__':
    unittest.main()
