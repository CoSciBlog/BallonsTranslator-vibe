import numpy as np
import os
import os.path as osp
import shutil
import tempfile
import traceback
from threading import Event
from typing import List, Optional

from qtpy.QtCore import Qt, Signal, QUrl, QThread, QObject, QRunnable, QSize, QThreadPool
from qtpy.QtGui import QCloseEvent, QImage, QImageReader, QPainter, QPixmap
from qtpy.QtWidgets import QApplication, QDialog, QMessageBox, QFileDialog, QWidget

from ballontranslator.utils import shared
from ballontranslator.utils.logger import logger as LOGGER
from ballontranslator.utils.io_utils import imread, imwrite
from ballontranslator.utils.message import create_error_dialog
from ballontranslator.utils.proj_imgtrans import PageResetSnapshot, ProjImgTrans
from ballontranslator.utils.upscale import stage_upscaled_pages
from .custom_widget import ProgressMessageBox
from .misc import pixmap2ndarray


class ThreadBase(QThread):

    _thread_exception_type = None
    _thread_error_msg = 'Thread job failed.'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.job = None

    def on_exec_failed(self):
        return
    
    def run(self):
        if self.job is not None:
            try:
                self.job()
            except Exception as e:
                self.on_exec_failed()
                create_error_dialog(e, self._thread_error_msg, self._thread_exception_type)
        self.job = None

class ImgSaveThread(ThreadBase):

    img_writed = Signal(str)
    _thread_exception_type = 'ImgSaveThread'
    _thread_error_msg = 'Failed to save image.'

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.im_save_list = []
        # Track image stems so saving in another format can recover a failure.
        self.failed_paths: set[str] = set()
        self.finished.connect(self._start_pending_saves)

    def wait_for_saves(self, parent: Optional[QWidget]) -> bool:
        """Drain queued writes without freezing Qt; cancellation leaves them running.

        >>> writer = ImgSaveThread()
        >>> writer.wait_for_saves(None)
        True
        """
        if not self.isRunning() and not self.im_save_list:
            return True
        progress = None
        if not shared.HEADLESS:
            progress = ProgressMessageBox(self.tr('Saving image...'), False, parent)
            progress.task_progress_bar.progressbar.setRange(0, 0)
            self.finished.connect(progress.accept)
        try:
            while self.isRunning() or self.im_save_list:
                if not self.isRunning():
                    self.wait()
                    if not self.im_save_list:
                        break
                    self._start_pending_saves()
                if progress is None:
                    self.wait()
                elif progress.exec_() != QDialog.DialogCode.Accepted:
                    return False
            return True
        finally:
            if progress is not None:
                self.finished.disconnect(progress.accept)
                progress.deleteLater()

    def saveImg(
        self, save_path: str, img: QImage | QPixmap | np.ndarray | str,
        pagename_in_proj: str = '', save_params: Optional[dict] = None,
        keep_alpha: bool = False,
    ) -> None:
        """Queue rendered pixels or a source path for background image saving."""
        self.im_save_list.append((save_path, img, pagename_in_proj, save_params, keep_alpha))
        self._start_pending_saves()

    def _start_pending_saves(self) -> None:
        # A save enqueued as the worker exits is picked up by finished.
        if self.im_save_list and not self.isRunning():
            self.job = self._save_img
            self.start()

    def _save_img(self) -> None:
        while self.im_save_list:
            save_path, img, pagename_in_proj, save_params, keep_alpha = self.im_save_list[0]
            path_stem = osp.splitext(save_path)[0]
            try:
                if isinstance(img, str):
                    self._save_source_image(img, save_path, **(save_params or {}))
                else:
                    if isinstance(img, (QImage, QPixmap)):
                        img = pixmap2ndarray(img, keep_alpha=keep_alpha)
                    imwrite(save_path, img, **(save_params or {}))
            except Exception as error:
                self.failed_paths.add(path_stem)
                create_error_dialog(error, self._thread_error_msg, self._thread_exception_type)
            else:
                self.failed_paths.discard(path_stem)
                self.img_writed.emit(pagename_in_proj)
            finally:
                self.im_save_list.pop(0)

    @staticmethod
    def _save_source_image(source: str, destination: str, *, quality: int) -> None:
        """Export a source page without touching its project or canvas state."""
        directory = osp.dirname(destination)
        os.makedirs(directory, exist_ok=True)
        extension = osp.splitext(destination)[1].lower()
        with tempfile.TemporaryDirectory(prefix='.result_', dir=directory) as staging:
            target = osp.join(staging, osp.basename(destination))
            if osp.splitext(source)[1].lower() == extension:
                shutil.copyfile(source, target)
            else:
                image = imread(source)
                if image is None:
                    raise OSError(f'Unable to read source image: {source}')
                imwrite(target, image, ext=extension, quality=quality)
            os.replace(target, destination)



class _PageThumbnailSignals(QObject):
    loaded = Signal(int, int, str, QImage)


class PageThumbnailLoader(QRunnable):
    """Decode one project's small previews without retaining source images.

    One decoder at a time bounds temporary memory for large/upscaled pages.
    Cancellation is checked between reads and before delivering a result; the
    view also validates generations because queued signals can outlive a job.

    >>> loader = PageThumbnailLoader('', ['missing.png'], QSize(48, 48), 1.0, 0)
    >>> loader.cancelled.set()
    >>> loader.run()  # Cancelled work performs no file IO.
    """

    @staticmethod
    def thread_pool() -> QThreadPool:
        # The pool belongs to this QApplication, not a module-level wrapper
        # that becomes invalid when Qt is shut down and constructed again.
        app = QApplication.instance()
        if app is None:
            raise RuntimeError('Page thumbnails require a QApplication.')
        pool = app.findChild(QThreadPool, 'PageThumbnailPool', Qt.FindChildOption.FindDirectChildrenOnly)
        if pool is None:
            pool = QThreadPool(app)
            pool.setObjectName('PageThumbnailPool')
            pool.setMaxThreadCount(1)
        return pool

    def __init__(
        self, directory: str, page_names: List[str], size: QSize,
        device_pixel_ratio: float, generation: int,
    ) -> None:
        super().__init__()
        self.signals = _PageThumbnailSignals()
        self.cancelled = Event()
        self.directory = directory
        self.page_names = page_names
        self.size = size
        self.device_pixel_ratio = device_pixel_ratio
        self.generation = generation

    def run(self) -> None:
        for row, page_name in enumerate(self.page_names):
            if self.cancelled.is_set():
                return
            try:
                reader = QImageReader(osp.join(self.directory, page_name))
                reader.setAutoTransform(True)
                source_size = reader.size()
                if source_size.isValid():
                    reader.setScaledSize(source_size.scaled(self.size, Qt.AspectRatioMode.KeepAspectRatio))
                image = reader.read()
                if image.isNull():
                    LOGGER.warning('Cannot load page thumbnail %s: %s', page_name, reader.errorString())
                    continue
                image = image.scaled(
                    self.size, Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                # Keep decoration bounds stable for landscape/portrait pages.
                thumbnail = QImage(self.size, QImage.Format.Format_ARGB32_Premultiplied)
                thumbnail.fill(Qt.GlobalColor.transparent)
                painter = QPainter(thumbnail)
                try:
                    painter.drawImage(
                        (self.size.width() - image.width()) // 2,
                        (self.size.height() - image.height()) // 2, image,
                    )
                finally:
                    painter.end()
                thumbnail.setDevicePixelRatio(self.device_pixel_ratio)
                if self.cancelled.is_set():
                    return
                self.signals.loaded.emit(self.generation, row, page_name, thumbnail)
            except Exception:
                LOGGER.exception('Cannot load page thumbnail %s', page_name)


class ProjectImageFormatThread(QThread):
    def __init__(self, project: ProjImgTrans, parent: QWidget) -> None:
        super().__init__(parent)
        self.project = project
        self.failures: list[str] = []

    def run(self) -> None:
        try:
            self.failures = self.project.match_generated_image_formats()
        except Exception as error:
            self.failures = [str(error)]


class ProjectImageFormatProgress(ProgressMessageBox):
    def reject(self) -> None:
        # Keep project editing blocked until the active file transaction settles.
        pass

    def closeEvent(self, event: QCloseEvent) -> None:
        event.ignore()


class PageResetThread(QThread):
    """Run a page reset or its undo off the Qt main thread."""

    def __init__(
        self, project: ProjImgTrans, page_name: str, parent: QWidget,
        undo: Optional[PageResetSnapshot] = None,
    ) -> None:
        super().__init__(parent)
        self.project = project
        self.page_name = page_name
        self.undo = undo
        self.snapshot: Optional[PageResetSnapshot] = None
        self.error: Optional[Exception] = None

    def run(self) -> None:
        try:
            if self.undo is None:
                self.snapshot = self.project.reset_page_data(self.page_name)
            else:
                self.project.restore_page_reset(self.undo)
        except Exception as error:
            self.error = error

class ImgTransProjFileIOThread(ThreadBase):

    fin_page = Signal()
    fin_io = Signal()

    _thread_exception_type = 'ImgTransProjFileIOThread'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.proj: ProjImgTrans = None
        self.fin_counter = 0
        self.num_pages = 0
        self.fin_page.connect(self.on_fin_page)
        self.progress_bar = ProgressMessageBox('task')

    def on_fin_page(self):
        self.fin_counter += 1
        progress = int(self.fin_counter / self.num_pages * 100)
        self.progress_bar.updateTaskProgress(progress)
        if self.fin_counter == self.num_pages:
            self.progress_bar.hide()

    def on_exec_failed(self):
        self.progress_bar.hide()


class ExportDocThread(ImgTransProjFileIOThread):

    _thread_error_msg = 'Failed to export Doc'

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.progress_bar.setTaskName(self.tr('Export as doc...'))

    def exportAsDoc(self, proj: ProjImgTrans):
        doc_path = proj.doc_path()
        if osp.exists(doc_path):
            msg = QMessageBox()
            msg.setText(self.tr('Overwrite ') + doc_path + '?')
            msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
            ret = msg.exec_()
            if ret == QMessageBox.StandardButton.No:
                return
        if self.job is None:
            self.proj = proj
            self.job = self._export_as_doc
            self.start()
            self.progress_bar.updateTaskProgress(0)
            self.progress_bar.show()

    def _export_as_doc(self):
        if self.proj is None:
            return
        self.fin_counter = 0
        self.num_pages = self.proj.num_pages
        if self.num_pages > 0:
            self.proj.dump_doc(fin_page_signal=self.fin_page)
        self.proj = None
        self.progress_bar.hide()
        self.fin_io.emit()


class ImportDocThread(ImgTransProjFileIOThread):

    _thread_error_msg = 'Failed to import Doc'

    def __init__(self, parent, *args, **kwargs):
        super().__init__(parent, *args, **kwargs)
        self.progress_bar.setTaskName(self.tr('Import doc...'))
        self.doc_path = None
    
    def importDoc(self, proj: ProjImgTrans):
        dialog = QFileDialog()
        dialog.setDefaultSuffix('.docx')
        url = QUrl(proj.directory)
        doc_path = dialog.getOpenFileUrl(self.parent(), self.tr('Import *.docx'), directory=url, filter="Microsoft Word Documents (*.doc *.docx)")[0].toLocalFile()
        if osp.exists(doc_path) and self.job is None:
            self.proj = proj
            self.job = self._import_doc
            self.doc_path = doc_path
            self.start()
            self.progress_bar.updateTaskProgress(0)
            self.progress_bar.show()

    def _import_doc(self):
        if self.proj is None:
            return
        self.fin_counter = 0
        self.num_pages = self.proj.num_pages
        self.proj.load_doc(self.doc_path, fin_page_signal=self.fin_page)
        self.proj = None
        self.progress_bar.hide()
        self.fin_io.emit()


class ProjectUpscaleThread(ThreadBase):
    """Stage fixed 2x page replacements away from the Qt main thread."""

    progress_changed = Signal(int, int)
    upscale_finished = Signal(object, object, bool, str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.directory = ''
        self.page_names = []
        self.skip_existing = False
        self._stop_requested = False

    def run_upscale(
        self, directory: str, page_names: list[str], *, skip_existing: bool = False,
    ) -> bool:
        if self.isRunning():
            return False
        self.directory = directory
        self.page_names = list(page_names)
        self.skip_existing = skip_existing
        self._stop_requested = False
        self.job = self._run_upscale
        self.start()
        return True

    def request_stop(self) -> None:
        self._stop_requested = True

    def _run_upscale(self) -> None:
        try:
            replacements, failures, stopped, staging_dir = (
                stage_upscaled_pages(
                    self.directory,
                    self.page_names,
                    skip_existing=self.skip_existing,
                    progress_callback=self.progress_changed.emit,
                    stop_requested=lambda: self._stop_requested,
                )
            )
        except Exception as error:
            LOGGER.exception('Unable to stage project image upscaling.')
            replacements = []
            failures = [('', str(error))]
            stopped = False
            staging_dir = ''
        self.upscale_finished.emit(
            replacements,
            failures,
            stopped,
            staging_dir,
        )


class MergeThread(ThreadBase):
    """区域合并后台线程"""
    progress_changed = Signal(int, int)  # (当前进度, 总数)
    merge_finished = Signal(int, int)  # (成功数, 失败数)
    
    _thread_exception_type = 'MergeThread'
    _thread_error_msg = 'Region merge failed'
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.json_path = None
        self.img_list = []
        self.config = None
        self.stop_requested = False
        self._thread_error_msg = self.tr('Region merge failed')
        self.progress_bar = ProgressMessageBox(self.tr('Region merge: '), show_stop_btn=True)
    
    def runMerge(self, json_path: str, img_list: list, config: dict):
        """启动合并任务"""
        if self.isRunning():
            return False
        self.json_path = json_path
        self.img_list = img_list
        self.config = config
        self.stop_requested = False
        self.job = self._run_merge
        self.start()
        return True
    
    def requestStop(self):
        """请求停止"""
        self.stop_requested = True
    
    def _run_merge(self):
        """执行合并任务 - 优化版：只读写一次JSON文件"""
        from ballontranslator.utils import merger
        import json
        import copy
        
        success_count = 0
        fail_count = 0
        total = len(self.img_list)
        
        # 一次性读取JSON文件
        try:
            with open(self.json_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
        except Exception as e:
            LOGGER.error(f'Failed to read JSON file: {e}')
            self.merge_finished.emit(0, total)
            return
        
        if 'pages' not in data:
            LOGGER.error('The JSON file is not in BallonsTranslator format')
            self.merge_finished.emit(0, total)
            return
        
        modified = False
        
        # 在内存中处理所有图片
        failed_images = []  # 记录失败的图片
        
        for i, img_name in enumerate(self.img_list):
            if self.stop_requested:
                LOGGER.info('Region merge was stopped by the user')
                break
            
            if img_name not in data['pages']:
                fail_count += 1
                failed_images.append((img_name, "Image not found in JSON"))
                self.progress_changed.emit(i + 1, total)
                continue
            
            initial_shapes = data['pages'][img_name]
            if not initial_shapes:
                fail_count += 1
                failed_images.append((img_name, "No text boxes"))
                self.progress_changed.emit(i + 1, total)
                continue
            
            try:
                initial_count = len(initial_shapes)
                final_shapes, total_merged = merger.perform_configured_merge(
                    initial_shapes,
                    self.config,
                )
                
                if total_merged > 0:
                    data['pages'][img_name] = final_shapes
                    modified = True
                    success_count += 1
                else:
                    fail_count += 1
                    # 分析失败原因
                    labels = set(s.get('label', '') for s in initial_shapes)
                    reason = f"No mergeable boxes ({initial_count} boxes, labels: {', '.join(labels) or 'none'})"
                    failed_images.append((img_name, reason))
                    
            except Exception as e:
                LOGGER.error(f'Failed to merge {img_name}: {e}')
                fail_count += 1
                failed_images.append((img_name, f"Error: {e}"))
            
            self.progress_changed.emit(i + 1, total)
        
        # 打印失败的图片列表
        if failed_images:
            print(f"\n{'='*60}")
            print(f"Region merge failure list ({len(failed_images)} total):")
            print(f"{'='*60}")
            for img_name, reason in failed_images:
                print(f"  {img_name}: {reason}")
            print(f"{'='*60}\n")
        
        # 一次性写入JSON文件
        if modified and not self.stop_requested:
            try:
                with open(self.json_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
            except Exception as e:
                LOGGER.error(f'Failed to write JSON file: {e}')
        
        self.merge_finished.emit(success_count, fail_count)
