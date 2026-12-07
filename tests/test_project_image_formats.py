import os
import time
from pathlib import Path
from unittest.mock import Mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import numpy as np
import pytest
from qtpy.QtCore import QCoreApplication, QEvent, QThread
from qtpy.QtWidgets import QApplication, QWidget

from ballontranslator.ui.io_thread import ImgSaveThread
from ballontranslator.ui.mainwindow import MainWindow
from ballontranslator.utils import project_image_formats, shared
from ballontranslator.utils.config import pcfg
from ballontranslator.utils.io_utils import imread, imwrite
from ballontranslator.utils.proj_imgtrans import ProjImgTrans


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(pcfg, 'imgsave_ext', '.jpg')
    monkeypatch.setattr(pcfg, 'imgsave_quality', 90)
    monkeypatch.setattr(pcfg, 'intermediate_imgsave_ext', '.webp')
    monkeypatch.setattr(pcfg, 'intermediate_imgsave_quality', 90)
    imwrite(str(tmp_path / 'page.png'), np.full((24, 32, 3), 159, np.uint8))
    project = ProjImgTrans(str(tmp_path))
    Path(project.result_dir()).mkdir()
    return project


def test_conversion_uses_both_formats_and_removes_only_its_backup(project):
    directory = Path(project.directory)
    mask = np.zeros((24, 32), np.uint8)
    mask[2:15, 8:16] = 87
    inpainted = np.full((24, 32, 4), 80, np.uint8)
    inpainted[..., 3] = 123
    files = {
        directory / 'mask' / 'page.png': mask,
        directory / 'inpainted' / 'page.png': inpainted,
        directory / 'result' / 'page.png': inpainted[..., :3].copy(),
    }
    for path, data in files.items():
        imwrite(str(path), data)
    originals = {path: path.read_bytes() for path in files}
    source = (directory / 'page.png').read_bytes()
    note = directory / 'result' / 'note.txt'
    note.write_text('note', encoding='utf-8')
    previous_backup = directory / '.image_format_backup_previous'
    previous_backup.mkdir()
    (previous_backup / 'page.png').write_bytes(originals[directory / 'result' / 'page.png'])

    project.load(project.directory)
    assert all(path.read_bytes() == data for path, data in originals.items())
    assert project.match_generated_image_formats() == []

    assert all(not path.exists() for path in files)
    assert list(directory.glob('.image_format_backup_*')) == [previous_backup]
    assert (previous_backup / 'page.png').read_bytes() == originals[directory / 'result' / 'page.png']
    assert (directory / 'page.png').read_bytes() == source
    assert note.read_text(encoding='utf-8') == 'note'
    np.testing.assert_array_equal(project.load_mask_by_imgname('page.png'), mask)
    np.testing.assert_array_equal(imread(directory / 'inpainted' / 'page.webp')[..., 3], inpainted[..., 3])
    assert imread(directory / 'result' / 'page.jpg').shape == (24, 32, 3)
    target = directory / 'result' / 'page.jpg'
    saved = target.stat().st_mtime_ns
    assert project.match_generated_image_formats() == []
    assert target.stat().st_mtime_ns == saved
    assert list(directory.glob('.image_format_backup_*')) == [previous_backup]


@pytest.mark.parametrize('preferred_is_newest', [True, False])
def test_newest_version_wins_and_older_variants_leave_the_active_folder(project, preferred_is_newest):
    directory = Path(project.mask_dir())
    preferred = directory / 'page.webp'
    legacy = directory / 'page.png'
    baseline = np.full((24, 32), 20, np.uint8)
    alternative = np.full((24, 32), 200, np.uint8)
    imwrite(str(preferred), baseline, ext='.webp', quality=101)
    imwrite(str(legacy), alternative)
    os.utime(legacy, (100, 100))
    timestamp = 200 if preferred_is_newest else 90
    os.utime(preferred, (timestamp, timestamp))
    preferred_bytes = preferred.read_bytes()

    assert project.match_generated_image_formats() == []

    assert not legacy.exists()
    assert not list(Path(project.directory).glob('.image_format_backup_*'))
    if preferred_is_newest:
        assert preferred.read_bytes() == preferred_bytes
    else:
        np.testing.assert_array_equal(project.load_mask_by_imgname('page.png'), alternative)


@pytest.mark.parametrize('failure', ['encode', 'install', 'restore'])
def test_conversion_failure_preserves_both_old_versions(project, monkeypatch, failure):
    directory = Path(project.mask_dir())
    source, target = directory / 'page.png', directory / 'page.webp'
    image = np.full((24, 32), 120, np.uint8)
    imwrite(str(source), image)
    imwrite(str(target), image + 30, ext='.webp', quality=101)
    os.utime(source, (200, 200))
    os.utime(target, (100, 100))
    before = {path: path.read_bytes() for path in (source, target)}
    if failure == 'encode':
        monkeypatch.setattr(project_image_formats, 'imwrite', Mock(side_effect=OSError('encoding failed')))
    else:
        replace = os.replace

        def fail_install(old, new):
            if Path(new) == target and Path(old).parent.name.startswith('.format_staging_'):
                raise OSError('install failed')
            if failure == 'restore' and Path(new) == source and Path(old).parent.parent.name.startswith('.image_format_backup_'):
                raise OSError('restore failed')
            replace(old, new)

        monkeypatch.setattr(project_image_formats.os, 'replace', fail_install)

    assert len(project.match_generated_image_formats()) == 1
    assert target.read_bytes() == before[target]
    if failure == 'restore':
        backup = next(Path(project.directory).glob('.image_format_backup_*'))
        assert not source.exists()
        assert (backup / 'mask' / source.name).read_bytes() == before[source]
    else:
        assert source.read_bytes() == before[source]
        assert set(directory.iterdir()) == {source, target}


class _ProjectOpenWindow(QWidget):
    OpenProj = MainWindow.OpenProj
    openDir = MainWindow.openDir
    openJsonProj = MainWindow.openJsonProj
    _prepare_project_open = MainWindow._prepare_project_open
    _flush_failed_pipeline_save = MainWindow._flush_failed_pipeline_save
    _match_project_image_formats = MainWindow._match_project_image_formats


@pytest.mark.parametrize('from_json, headless', [(True, False), (False, False), (False, True)])
def test_open_converts_before_updating_the_page_list(project, monkeypatch, from_json, headless):
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(shared, 'HEADLESS', headless)
    monkeypatch.setattr(pcfg, 'let_textstyle_indep_flag', False)
    source = Path(project.mask_dir()) / 'page.png'
    imwrite(str(source), np.full((24, 32), 100, np.uint8))
    window = _ProjectOpenWindow()
    window.opening_dir = False
    window.imgtrans_proj = ProjImgTrans()
    window.imsave_thread = ImgSaveThread(window)
    window.module_manager = Mock(page_save_pending=False, pipeline_save_failed=False, pipelineBusy=Mock(return_value=False))
    window.project_upscale_thread = Mock(isRunning=Mock(return_value=False))
    window._page_reset_operation = window._pending_reinpaint_request = None
    window._pending_project_upscale = window._active_project_upscale = window._batch_options = None
    window.canvas = Mock()
    window.st_manager = Mock()
    window.leftBar = Mock()
    window.glossary_window = None
    window.pipeline_history_window = None
    window._dismiss_translation_benchmark_preview = Mock()
    window.generate_tif_thumbnails = Mock()
    window._update_project_title = Mock()
    worker_threads = []
    convert = window.imgtrans_proj.match_generated_image_formats

    def convert_slowly():
        worker_threads.append(QThread.currentThread() is window.thread())
        time.sleep(0.08)
        return convert()

    monkeypatch.setattr(window.imgtrans_proj, 'match_generated_image_formats', convert_slowly)

    def update_pages():
        assert not source.exists()
        assert source.with_suffix('.webp').is_file()
        assert not list(Path(project.directory).glob('.image_format_backup_*'))

    window.updatePageList = Mock(side_effect=update_pages)
    try:
        if from_json:
            assert window.openJsonProj(project.proj_path)
        else:
            window.OpenProj(project.directory)
        window.updatePageList.assert_called_once()
        assert worker_threads == [False]
        assert not window.opening_dir
    finally:
        window.imgtrans_proj.close_project_glossary()
        project.close_project_glossary()
        window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        app.processEvents()
