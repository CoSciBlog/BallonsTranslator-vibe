import os
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from qtpy.QtGui import QKeySequence
from qtpy.QtWidgets import QAction, QApplication, QMainWindow

from ballontranslator.ui.batch_processing_dialog import BatchProcessingDialog
from ballontranslator.ui.mainwindow import MainWindow
from ballontranslator.ui.mainwindowbars import TitleBar
from ballontranslator.ui.run_pipeline_dialog import RunPipelineDialog
from ballontranslator.utils import shared
from ballontranslator.utils.config import pcfg
from ballontranslator.utils.proj_imgtrans import ProjImgTrans


def _app():
    return QApplication.instance() or QApplication([])


def test_tools_menu_exposes_current_and_all_page_reinpainting():
    app = _app()
    window = QMainWindow()
    title_bar = TitleBar(window)
    actions = {
        action.text(): action
        for action in title_bar.findChildren(QAction)
    }

    assert 'Re-run Inpainting Current Page' in actions
    assert 'Re-run Inpainting All Pages' in actions
    assert actions['Re-run Inpainting Current Page'].shortcut() == QKeySequence(
        'Ctrl+Shift+I'
    )
    assert actions['Pipeline History'].shortcut() == QKeySequence(
        'Ctrl+Shift+H'
    )

    title_bar.deleteLater()
    window.deleteLater()
    app.processEvents()


def test_run_dialog_updates_shared_reinpaint_mask_options(monkeypatch):
    app = _app()
    monkeypatch.setattr(pcfg.module, 'enable_inpaint_optimization', False)
    monkeypatch.setattr(pcfg.drawpanel, 'reinpaint_dilate_ksize', 0)
    monkeypatch.setattr(pcfg.drawpanel, 'reinpaint_full_page', True)
    monkeypatch.setattr(pcfg.drawpanel, 'reinpaint_full_page_radius', -1)
    with patch('ballontranslator.ui.run_pipeline_dialog.save_config'):
        dialog = RunPipelineDialog()
        dialog.optimize_reinpaint_masks.click()
        assert dialog.reinpaint_mask_expansion.value() == -1
        dialog.reinpaint_mask_expansion.setValue(15)
        assert pcfg.drawpanel.reinpaint_full_page_radius == 15
        dialog.reinpaint_full_page.click()
        assert pcfg.drawpanel.reinpaint_full_page is False
        assert dialog.reinpaint_mask_expansion.value() == 0
        dialog.reinpaint_mask_expansion.setValue(3)
        assert pcfg.module.enable_inpaint_optimization is True
        assert pcfg.drawpanel.reinpaint_dilate_ksize == 3
        dialog.reinpaint_full_page.click()
        assert dialog.reinpaint_mask_expansion.value() == 15
        dialog.deleteLater()
        app.processEvents()


def test_batch_dialog_exports_reinpaint_option():
    app = _app()
    dialog = BatchProcessingDialog()
    dialog.reinpaint_check.setChecked(True)

    assert dialog.options().rerun_inpaint is True

    dialog.deleteLater()
    app.processEvents()


def test_failed_background_write_blocks_manual_rerun_until_retry(tmp_path):
    from PIL import Image

    Image.new('RGB', (8, 10)).save(tmp_path / '001.png')
    project = ProjImgTrans(str(tmp_path))
    project.current_img = '001.png'
    failed = {os.path.splitext(project.get_inpainted_path())[0]}
    window = SimpleNamespace(
        imgtrans_proj=project, imsave_thread=SimpleNamespace(failed_paths=failed),
        canvas=Mock(), module_manager=Mock(), _begin_pipeline_history=Mock(), tr=str,
    )
    try:
        with patch('ballontranslator.ui.mainwindow.create_info_dialog') as message:
            MainWindow._start_reinpaint(window, ['001.png'], manual=True)
            message.assert_called_once()
            window.canvas.setProjSaveState.assert_called_once_with(True)
            window.module_manager.runReinpaintPipeline.assert_not_called()
            failed.clear()
            MainWindow._start_reinpaint(window, ['001.png'], manual=True)
            window.module_manager.runReinpaintPipeline.assert_called_once_with(['001.png'])
    finally:
        project.close_project_glossary()


@pytest.mark.parametrize('save_error', [None, OSError('Disk write failed')])
def test_manual_reinpaint_saves_without_an_information_popup(monkeypatch, save_error) -> None:
    monkeypatch.setattr(shared, 'HEADLESS', False)
    monkeypatch.setattr(shared, 'args', SimpleNamespace(
        export_translation_txt=False, export_source_txt=False,
    ))
    monkeypatch.setattr(pcfg.module, 'empty_runcache', False)
    project = SimpleNamespace(current_img='001.png', save=Mock(side_effect=save_error))
    thread = SimpleNamespace(isStopRequested=lambda: False, reinpainted_pages={'001.png'})
    window = SimpleNamespace(
        backup_blkstyles={}, module_manager=SimpleNamespace(imgtrans_thread=thread),
        imgtrans_proj=project, canvas=Mock(), pageList=Mock(), tr=str,
        _reinpaint_active_pages=['001.png'], _manual_reinpaint_active=True,
    )
    with (
        patch('ballontranslator.ui.mainwindow.create_info_dialog') as info,
        patch('ballontranslator.ui.mainwindow.create_error_dialog') as error,
    ):
        MainWindow.on_imgtrans_pipeline_finished(window)

    project.save.assert_called_once_with(keep_exist_as_backup=True)
    window.canvas.updateCanvas.assert_called_once()
    info.assert_not_called()
    if save_error is None:
        error.assert_not_called()
    else:
        error.assert_called_once_with(save_error, 'Failed to save the re-inpainted project.')
