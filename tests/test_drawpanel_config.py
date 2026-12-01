import json
import tempfile
import unittest
from pathlib import Path

from ballontranslator.utils.config import DrawPanelConfig, ProgramConfig, json_dump_program_config


class DrawPanelConfigTest(unittest.TestCase):
    def test_full_page_reinpaint_defaults_and_radius_override(self) -> None:
        drawing = self.load_config({'drawpanel': {'recttool_dilate_ksize': 15}}).drawpanel
        self.assertTrue(drawing.reinpaint_full_page)
        self.assertEqual(drawing.reinpaint_full_page_radius, -1)
        config = self.load_config({'drawpanel': {'reinpaint_full_page_radius': 0, 'reinpaint_full_page': False}})
        restarted = self.load_config(json.loads(json_dump_program_config(config)))
        self.assertEqual(restarted.drawpanel.reinpaint_full_page_radius, 0)
        self.assertFalse(restarted.drawpanel.reinpaint_full_page)
        with self.assertLogs('BallonTranslator', level='WARNING'):
            drawing = self.load_config({'drawpanel': {
                'reinpaint_full_page_radius': -2, 'reinpaint_full_page': 'yes',
                'recttool_dilate_ksize': 101, 'reinpaint_dilate_ksize': 4,
            }}).drawpanel
        self.assertTrue(drawing.reinpaint_full_page)
        self.assertEqual(drawing.reinpaint_full_page_radius, -1)
        self.assertEqual(drawing.recttool_dilate_ksize, 2)
        self.assertEqual(drawing.reinpaint_dilate_ksize, 4)

    def test_legacy_reinpaint_settings_round_trip_and_invalid_fields_default(self) -> None:
        payload = {
            'module': {'enable_inpaint_optimization': True},
            'drawpanel': {'reinpaint_dilate_ksize': 3, 'pentool_width': 12.5},
        }
        config = self.load_config(payload)
        restarted = self.load_config(json.loads(json_dump_program_config(config)))
        self.assertTrue(restarted.module.enable_inpaint_optimization)
        self.assertEqual(restarted.drawpanel.reinpaint_dilate_ksize, 3)
        self.assertFalse(self.load_config({}).module.enable_inpaint_optimization)
        self.assertEqual(self.load_config({}).drawpanel.reinpaint_dilate_ksize, 0)
        for invalid in (None, True, '3', 2.5, -1, 101, [], {}):
            with self.subTest(value=invalid), self.assertLogs('BallonTranslator', level='WARNING'):
                loaded = self.load_config({
                    'drawpanel': {**payload['drawpanel'], 'reinpaint_dilate_ksize': invalid},
                })
            self.assertEqual(loaded.drawpanel.reinpaint_dilate_ksize, 0)
            self.assertEqual(loaded.drawpanel.pentool_width, 12.5)
        with self.assertLogs('BallonTranslator', level='WARNING'):
            loaded = self.load_config({'module': {'enable_inpaint_optimization': 'yes'}})
        self.assertFalse(loaded.module.enable_inpaint_optimization)

    def load_config(self, payload: dict) -> ProgramConfig:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            path.write_text(json.dumps(payload), encoding='utf-8')
            return ProgramConfig.load(str(path))

    def test_old_drawing_settings_use_defaults_independently_of_run(self) -> None:
        config = self.load_config({
            'module': {'inpainter': 'LLMInpaint', 'inpaint_llm_id': 'codex'},
            'drawpanel': {'pentool_width': 12.5, 'magicwand_tolerance': 77},
        })
        drawing = config.drawpanel
        self.assertEqual(drawing.inpainter, 'lama_large_512px')
        self.assertEqual(drawing.inpaint_llm_id, '')
        self.assertEqual(drawing.inpaint_llm_model, '')
        self.assertEqual(drawing.inpaint_prompt_override, '')
        self.assertTrue(drawing.rectool_use_mask)
        self.assertEqual(drawing.pentool_width, 12.5)
        self.assertEqual(drawing.magicwand_tolerance, 77)
        self.assertEqual(config.module.inpainter, 'LLMInpaint')
        self.assertEqual(config.module.inpaint_llm_id, 'codex')

    def test_draw_inpainter_settings_and_raw_prompt_survive_restart(self) -> None:
        settings = {
            'inpainter': 'LLMInpaint',
            'inpaint_llm_id': 'codex',
            'inpaint_llm_model': 'gpt-image-2',
            'inpaint_prompt_override': '\n  Remove only the marked lettering.\n\n ',
            'rectool_use_mask': False,
        }
        config = self.load_config({
            'module': {'inpainter': 'lama_mpe', 'inpaint_llm_id': 'openai'},
            'drawpanel': settings,
        })
        saved = json.loads(json_dump_program_config(config))
        self.assertEqual({key: saved['drawpanel'][key] for key in settings}, settings)
        restarted = self.load_config(saved)
        self.assertEqual({key: getattr(restarted.drawpanel, key) for key in settings}, settings)
        self.assertEqual(restarted.module.inpainter, 'lama_mpe')
        self.assertEqual(restarted.module.inpaint_llm_id, 'openai')

    def test_malformed_fields_default_independently_and_preserve_other_settings(self) -> None:
        settings = {
            'inpainter': 'LLMInpaint', 'inpaint_llm_id': 'codex',
            'inpaint_llm_model': 'chosen-model', 'inpaint_prompt_override': ' Keep this prompt. ',
            'pentool_width': 12.5,
        }
        for field in ('inpainter', 'inpaint_llm_id', 'inpaint_llm_model', 'inpaint_prompt_override'):
            for invalid in (None, True, 42, {}, []):
                with self.subTest(field=field, invalid=invalid), self.assertLogs('BallonTranslator', level='WARNING'):
                    loaded = self.load_config({'drawpanel': {**settings, field: invalid}}).drawpanel
                expected = {**settings, field: 'lama_large_512px' if field == 'inpainter' else ''}
                self.assertEqual({key: getattr(loaded, key) for key in settings}, expected)

    def test_blank_inpainter_defaults_and_whitespace_prompt_is_preserved(self) -> None:
        for name in ('', ' \t\n'):
            with self.subTest(name=name), self.assertLogs('BallonTranslator', level='WARNING'):
                drawing = DrawPanelConfig(inpainter=name, inpaint_prompt_override=' \n\t ')
            self.assertEqual(drawing.inpainter, 'lama_large_512px')
            self.assertEqual(drawing.inpaint_prompt_override, ' \n\t ')
        # Module membership belongs to lazy registry validation, not config loading.
        self.assertEqual(DrawPanelConfig(inpainter='custom-inpainter').inpainter, 'custom-inpainter')

    def test_invalid_use_mask_defaults_without_losing_other_settings(self) -> None:
        for value in (None, 0, 'false', [], {}):
            with self.subTest(value=value), self.assertLogs('BallonTranslator', level='WARNING'):
                drawing = self.load_config({'drawpanel': {
                    'rectool_use_mask': value, 'pentool_width': 12.5,
                }}).drawpanel
            self.assertTrue(drawing.rectool_use_mask)
            self.assertEqual(drawing.pentool_width, 12.5)


if __name__ == '__main__':
    unittest.main()
