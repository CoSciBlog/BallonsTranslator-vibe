import os
import unittest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from qtpy.QtCore import Qt
from qtpy.QtWidgets import QApplication, QWidget

from ballontranslator.ui.custom_widget.message import ImgtransProgressMessageBox


class ImgtransProgressMessageBoxTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def test_pipeline_progress_is_a_movable_native_dialog(self) -> None:
        parent = QWidget()
        dialog = ImgtransProgressMessageBox(parent)
        self.addCleanup(dialog.deleteLater)
        self.addCleanup(parent.deleteLater)

        flags = dialog.windowFlags()
        self.assertEqual(
            flags & Qt.WindowType.WindowType_Mask,
            Qt.WindowType.Window,
        )
        self.assertTrue(flags & Qt.WindowType.WindowTitleHint)
        self.assertTrue(flags & Qt.WindowType.CustomizeWindowHint)
        self.assertFalse(flags & Qt.WindowType.FramelessWindowHint)
        self.assertFalse(flags & Qt.WindowType.WindowCloseButtonHint)
        self.assertEqual(dialog.windowTitle(), 'BallonsTranslator')
        dialog.show_fitted()
        self.app.processEvents()
        self.assertTrue(dialog.isWindow())
        self.assertTrue(dialog.isVisible())
        dialog.hide()

    def test_batch_project_counts_are_hidden_outside_batch_runs(self) -> None:
        dialog = ImgtransProgressMessageBox()
        self.addCleanup(dialog.deleteLater)

        self.assertTrue(dialog.batch_progress_bar.isHidden())
        dialog.set_batch_project_progress(completed=3, total=10)
        self.assertFalse(dialog.batch_progress_bar.isHidden())
        self.assertEqual(
            dialog.batch_progress_bar.textlabel.text().strip(),
            'Batch processing:',
        )
        self.assertEqual(
            dialog.batch_progress_bar.verbose_label.text(),
            '3/10 completed, 7 remaining',
        )
        self.assertEqual(dialog.batch_progress_bar.progressbar.value(), 30)

        dialog.updateDetectProgress(50)
        dialog.show_fitted()
        self.app.processEvents()
        title = dialog.detect_bar.textlabel
        status = dialog.detect_bar.verbose_label
        label_gap = status.x() - (title.x() + title.width())
        self.assertGreaterEqual(label_gap, 0)
        self.assertLessEqual(label_gap, 16)
        self.assertFalse(title.text().endswith(' '))
        self.assertGreaterEqual(dialog.width(), 520)
        self.assertLessEqual(dialog.width(), 760)

        dialog.clear_batch_project_progress()
        self.assertTrue(dialog.batch_progress_bar.isHidden())
        self.assertEqual(dialog.batch_progress_bar.progressbar.value(), 0)


if __name__ == '__main__':
    unittest.main()
