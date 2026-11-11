import os
import unittest
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from qtpy.QtCore import QCoreApplication, QEvent
from qtpy.QtWidgets import QApplication

from ballontranslator.ui.configpanel import ConfigPanel, ModuleSettingsWidget
from ballontranslator.utils.config import pcfg


class ModuleSettingsConfigPanelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def tearDown(self) -> None:
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        super().tearDown()

    def test_module_pages_are_available_in_modules_section(self) -> None:
        panel = ConfigPanel()
        self.addCleanup(panel.deleteLater)

        self.assertTrue(
            {'textdetector', 'ocr', 'inpainter', 'translator'}.issubset(
                panel.configContent.section_index
            )
        )
        self.assertEqual(
            set(panel.module_settings_widgets),
            {'textdetector', 'ocr', 'inpainter', 'translator'},
        )
        self.assertEqual(panel.export_settings_btn.text(), 'Export Settings…')
        self.assertEqual(panel.import_settings_btn.text(), 'Import Settings…')
        self.assertTrue(panel.export_settings_btn.toolTip())
        self.assertTrue(panel.import_settings_btn.toolTip())

    def test_selection_and_parameter_edits_include_module_identity(self) -> None:
        editor = ModuleSettingsWidget(
            'textdetector', ['ctd', 'other'], 'ctd', None
        )
        self.addCleanup(editor.deleteLater)
        selections = []
        edits = []
        editor.module_selected.connect(
            lambda module_type, name: selections.append((module_type, name))
        )
        editor.paramwidget_edited.connect(
            lambda *args: edits.append(args)
        )

        params = {
            'detect_size': {
                'type': 'selector',
                'options': [1024, 1280],
                'value': 1280,
            }
        }
        editor.setModule('ctd', params)
        editor.param_widget.paramwidget_edited.emit(
            'detect_size', {'content': '1024'}
        )
        editor.module_selector.setCurrentText('other')

        self.assertEqual(selections, [('textdetector', 'other')])
        self.assertEqual(
            edits,
            [('textdetector', 'ctd', 'detect_size', {'content': '1024'})],
        )

    def test_empty_module_parameters_show_safe_fallback(self) -> None:
        editor = ModuleSettingsWidget('ocr', ['manga_ocr'], 'manga_ocr', None)
        self.addCleanup(editor.deleteLater)

        editor.setModule('manga_ocr', {})

        self.assertIsNone(editor.param_widget)
        self.assertFalse(editor.empty_label.isHidden())

    def test_inpaint_skip_simple_cases_setting_is_visible_and_persistent(self) -> None:
        with patch.object(pcfg.module, 'check_need_inpaint', True):
            panel = ConfigPanel()
            self.addCleanup(panel.deleteLater)
            panel.setupConfig()

            self.assertTrue(panel.check_need_inpaint_checker.isChecked())
            self.assertTrue(panel.check_need_inpaint_checker.toolTip())
            panel.check_need_inpaint_checker.click()

            self.assertFalse(pcfg.module.check_need_inpaint)

    def test_post_merge_controls_persist_and_request_current_page(self) -> None:
        with (
            patch.object(pcfg.module, 'post_merge_textboxes', False),
            patch.object(
                pcfg.module,
                'post_merge_mode',
                'VERTICAL_THEN_HORIZONTAL',
            ),
            patch.object(pcfg.module, 'post_merge_max_vertical_gap', 41),
            patch.object(pcfg.module, 'post_merge_max_horizontal_gap', 42),
            patch.object(pcfg.module, 'post_merge_min_width_overlap_ratio', 43),
            patch.object(pcfg.module, 'post_merge_min_height_overlap_ratio', 44),
        ):
            panel = ConfigPanel()
            self.addCleanup(panel.deleteLater)
            panel.setupConfig()
            self.assertIn('post_merge', panel.configContent.section_index)
            self.assertEqual(panel.post_merge_vgap_spin.value(), 41)
            self.assertEqual(panel.post_merge_hgap_spin.value(), 42)
            self.assertEqual(panel.post_merge_woverlap_spin.value(), 43)
            self.assertEqual(panel.post_merge_hoverlap_spin.value(), 44)
            requests = []
            panel.merge_current_page_requested.connect(
                lambda: requests.append(True)
            )

            self.assertTrue(panel.post_merge_mode_combobox.isEnabled())
            self.assertTrue(panel.post_merge_hgap_spin.isEnabled())
            panel.post_merge_hgap_spin.setValue(8)
            self.assertEqual(pcfg.module.post_merge_max_horizontal_gap, 8)
            self.assertFalse(pcfg.module.post_merge_textboxes)
            panel.post_merge_checker.click()
            panel.post_merge_mode_combobox.activated.emit(1)
            panel.post_merge_current_page_btn.click()

            self.assertTrue(pcfg.module.post_merge_textboxes)
            self.assertEqual(pcfg.module.post_merge_mode, 'HORIZONTAL')
            self.assertTrue(panel.post_merge_mode_combobox.isEnabled())
            self.assertEqual(requests, [True])


if __name__ == '__main__':
    unittest.main()
