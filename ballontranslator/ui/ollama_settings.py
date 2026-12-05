"""Manage the models installed on an Ollama profile's server."""

from __future__ import annotations

from copy import copy
from dataclasses import dataclass
from typing import TYPE_CHECKING

from qtpy.QtCore import QLocale, QThread, Qt, QUrl, Signal
from qtpy.QtGui import QShowEvent
from qtpy.QtWidgets import (
    QComboBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QSpinBox, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from ballontranslator.utils.config import pcfg
from ballontranslator.utils.llm_profiles import (
    LLMProfile, default_profile, ollama_tags_url, parse_ollama_thinking_capability, resolve_api_key,
)
from .llm_profile_widgets import OllamaModelPullThread

if TYPE_CHECKING:
    import httpx


@dataclass(frozen=True)
class ModelDetails:
    reasoning: bool | None
    levels: tuple[str, ...]
    embedded_mtp: bool

    @classmethod
    def from_show(cls, payload: dict) -> ModelDetails:
        """Read advertised GGUF layers and reuse the profile's reasoning detection.

        >>> ModelDetails.from_show({'model_info': {'general.architecture': 'qwen35',
        ...                                       'qwen35.nextn_predict_layers': 1}}).embedded_mtp
        True
        """
        thinking = parse_ollama_thinking_capability(payload)
        info = payload.get('model_info')
        layers = info.get(f"{info.get('general.architecture')}.nextn_predict_layers") if isinstance(info, dict) else None
        return cls(thinking.supported, thinking.options, type(layers) is int and layers > 0)


_active_jobs: set[QThread] = set()


class OllamaLibraryJob(QThread):
    """One inventory read or mutation on a fixed server, independent of the page lifetime."""

    listed = Signal(object)
    inspected = Signal(str, str, object)
    inventory_complete = Signal()
    changed = Signal(str)
    failed = Signal(str)

    def __init__(self, profile: LLMProfile, operation: str, *, model: str = '',
                 target: str = '', tokens: int = 4, cached: dict[str, ModelDetails] | None = None) -> None:
        super().__init__()
        self.endpoint = ollama_tags_url(profile)[:-len('tags')]
        self.api_key = resolve_api_key(profile)
        self.operation, self.model, self.target, self.tokens = operation, model, target, tokens
        self.cached = dict(cached or {})
        self.finished.connect(self._release)
        self.finished.connect(self.deleteLater)

    def start_job(self) -> None:
        _active_jobs.add(self)
        self.start()

    def _release(self) -> None:
        _active_jobs.discard(self)

    def _read_inventory(self, client: httpx.Client) -> None:
        response = client.get('tags')
        response.raise_for_status()
        entries = response.json()['models']
        if not isinstance(entries, list):
            raise ValueError(self.tr('Ollama returned an invalid model list.'))
        tags = {}
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            name = entry.get('name') or entry.get('model')
            if isinstance(name, str) and name.strip():
                size, digest = entry.get('size'), entry.get('digest')
                tags[name] = (size if type(size) is int and 0 <= size < 2**63 else None,
                              digest if isinstance(digest, str) else '')
        self.listed.emit(tags)
        known = set(self.cached)
        for name, (_, digest) in tags.items():
            if digest in known:
                continue
            details = self.cached.get(digest)
            if details is None:
                response = client.post('show', json={'model': name})
                if not response.is_success:
                    self.inspected.emit(name, digest, None)
                    continue
                metadata = response.json()
                if not isinstance(metadata, dict):
                    self.inspected.emit(name, digest, None)
                    continue
                details = ModelDetails.from_show(metadata)
                if digest:
                    self.cached[digest] = details
            self.inspected.emit(name, digest, details)
        self.inventory_complete.emit()

    def _create_mtp(self, client: httpx.Client) -> None:
        # Ollama resolves aliases (including an omitted :latest) and creation
        # replaces an existing tag, so ask the selected server about the target.
        target = client.post('show', json={'model': self.target})
        if target.is_success:
            raise ValueError(self.tr('This model name already exists. Choose a new name.'))
        if target.status_code != 404:
            target.raise_for_status()
        base = client.post('show', json={'model': self.model})
        base.raise_for_status()
        if not ModelDetails.from_show(base.json()).embedded_mtp:
            raise ValueError(self.tr('The base model does not report embedded MTP layers.'))
        created = client.post('create', json={
            'model': self.target, 'from': self.model, 'stream': False,
            'parameters': {'draft_num_predict': self.tokens},
        }, timeout=300)
        created.raise_for_status()
        if created.json().get('status') != 'success':
            raise ValueError(self.tr('Ollama did not confirm creation. Refresh the model list.'))
        self.changed.emit(self.target)

    def run(self) -> None:
        try:
            import httpx
        except ImportError as error:
            self.failed.emit(str(error))
            return
        try:
            headers = {'Authorization': f'Bearer {self.api_key}'} if self.api_key else {}
            with httpx.Client(base_url=self.endpoint, headers=headers, timeout=15) as client:
                if self.operation == 'list':
                    self._read_inventory(client)
                elif self.operation == 'delete':
                    client.request('DELETE', 'delete', json={'model': self.model}).raise_for_status()
                    self.changed.emit('')
                elif self.operation == 'create':
                    self._create_mtp(client)
        except httpx.HTTPStatusError as error:
            self.failed.emit(error.response.text.strip() or str(error))
        except Exception as error:
            self.failed.emit(str(error))


class OllamaSettingsPanel(QWidget):
    """Installed model inventory and operations for configured Ollama servers."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName('OllamaSettingsPanel')
        self.profiles: list[LLMProfile] = []
        self.job: QThread | None = None
        self.server_key: tuple[str, str] | None = None
        self.have_inventory = False
        self.rows: dict[str, QTreeWidgetItem] = {}
        self.cache: dict[str, ModelDetails] = {}
        self.reload_after_job = False
        self.select_after_reload = ''
        self.notice = ''

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        server_row = QHBoxLayout()
        self.servers = QComboBox()
        self.servers.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.servers.setAccessibleName(self.tr('Ollama server'))
        self.refresh_button = QPushButton(self.tr('Refresh'))
        server_row.addWidget(self.servers, 1)
        server_row.addWidget(self.refresh_button)
        layout.addLayout(server_row)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText(self.tr('Filter installed models'))
        self.filter.setClearButtonEnabled(True)
        layout.addWidget(self.filter)
        self.table = QTreeWidget()
        self.table.setObjectName('OllamaModelList')
        self.table.setMinimumSize(410, 240)
        self.table.setRootIsDecorated(False)
        self.table.setUniformRowHeights(True)
        self.table.setHeaderLabels([
            self.tr('Installed model'), self.tr('Disk size'), self.tr('Reasoning'), 'MTP',
        ])
        self.table.headerItem().setToolTip(3, self.tr('Embedded multi-token prediction layers'))
        self.table.header().setStretchLastSection(False)
        self.table.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.table.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        download_row = QHBoxLayout()
        self.download_name = QLineEdit()
        self.download_name.setPlaceholderText(self.tr('Model to download (name:tag or hf.co/…)'))
        self.download_button = QPushButton(self.tr('Download'))
        self.delete_button = QPushButton(self.tr('Delete selected…'))
        download_row.addWidget(self.download_name, 1)
        download_row.addWidget(self.download_button)
        download_row.addWidget(self.delete_button)
        layout.addLayout(download_row)

        mtp = QGroupBox(self.tr('Create MTP model'))
        form = QFormLayout(mtp)
        self.base_label = QLabel()
        self.base_label.setWordWrap(True)
        self.base_label.setTextFormat(Qt.TextFormat.PlainText)
        form.addRow(self.tr('Base model'), self.base_label)
        self.target = QLineEdit()
        self.target.setPlaceholderText(self.tr('New name, e.g. my-model:mtp'))
        form.addRow(self.tr('New model'), self.target)
        create_row = QHBoxLayout()
        self.tokens = QSpinBox()
        self.tokens.setRange(1, 64)
        self.tokens.setValue(4)
        self.create_button = QPushButton(self.tr('Create'))
        create_row.addWidget(self.tokens)
        create_row.addStretch()
        create_row.addWidget(self.create_button)
        form.addRow(self.tr('Draft tokens per step'), create_row)
        layout.addWidget(mtp)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.status)

        self.servers.currentIndexChanged.connect(self.refresh)
        self.refresh_button.clicked.connect(self.refresh)
        self.filter.textChanged.connect(self._filter_rows)
        self.table.itemSelectionChanged.connect(self._update_actions)
        self.download_name.textChanged.connect(self._update_actions)
        self.download_name.returnPressed.connect(self.download)
        self.download_button.clicked.connect(self.download)
        self.delete_button.clicked.connect(self.delete_selected)
        self.target.textChanged.connect(self._update_actions)
        self.create_button.clicked.connect(self.create_mtp)
        self._update_actions()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self.job is not None:
            return
        previous = self.servers.currentData()
        self.profiles = [copy(p) for p in pcfg.module.llm_profiles if ollama_tags_url(p)]
        if not self.profiles:
            self.profiles = [default_profile('Ollama')]
        self.servers.blockSignals(True)
        self.servers.clear()
        for profile in self.profiles:
            server = QUrl(ollama_tags_url(profile)[:-len('/api/tags')]).toDisplayString()
            self.servers.addItem(f'{profile.name} · {server}', profile.id)
        preferred = self.servers.findData(previous or pcfg.module.translator_llm_id)
        self.servers.setCurrentIndex(preferred if preferred >= 0 else max(self.servers.findData('ollama'), 0))
        self.servers.blockSignals(False)
        self.refresh()

    def refresh(self) -> None:
        if self.job is not None or self.servers.currentIndex() < 0:
            return
        profile = self.profiles[self.servers.currentIndex()]
        server_key = (profile.id, ollama_tags_url(profile))
        if server_key != self.server_key:
            self.server_key = server_key
            self.rows.clear()
            self.cache.clear()
            self.table.clear()
            self.notice = ''
        self.have_inventory = False
        self.status.setText(self.tr('Reading installed models…'))
        self._start(OllamaLibraryJob(profile, 'list', cached=self.cache))

    def _start(self, job: OllamaLibraryJob) -> None:
        self.job = job
        job.listed.connect(self._listed)
        job.inspected.connect(self._inspected)
        job.inventory_complete.connect(self._inventory_complete)
        job.changed.connect(self._changed)
        job.failed.connect(self._failed)
        job.finished.connect(self._finished)
        self._update_actions()
        job.start_job()

    def _listed(self, tags: dict[str, tuple[int | None, str]]) -> None:
        self.have_inventory = True
        for name in self.rows.keys() - tags.keys():
            self.table.takeTopLevelItem(self.table.indexOfTopLevelItem(self.rows.pop(name)))
        digests = {digest for _, digest in tags.values()}
        self.cache = {digest: info for digest, info in self.cache.items() if digest in digests}
        for name, (size, digest) in tags.items():
            item = self.rows.get(name)
            if item is None:
                item = self.rows[name] = QTreeWidgetItem(self.table, [name])
                item.setToolTip(0, name)
            item.setText(1, QLocale().formattedDataSize(size, 1) if size is not None else '—')
            cached = self.cache.get(digest)
            if cached is not None:
                self._inspected(name, digest, cached)
            else:
                item.setText(2, '…')
                item.setToolTip(2, '')
                item.setText(3, '…')
                item.setData(0, Qt.ItemDataRole.UserRole, False)
        self._filter_rows()
        if self.select_after_reload:
            item = self.rows.get(self.select_after_reload) or self.rows.get(self.select_after_reload + ':latest')
            if item is not None:
                self.filter.clear()
                self.table.setCurrentItem(item)
                self.table.scrollToItem(item)
            self.select_after_reload = ''

    def _inspected(self, name: str, digest: str, info: ModelDetails | None) -> None:
        item = self.rows[name]
        if info is not None and digest:
            self.cache[digest] = info
        label = self.tr('Unreported')
        if info is not None and info.reasoning is not None:
            label = self.tr('Yes') if info.reasoning else self.tr('No')
        item.setText(2, label)
        item.setToolTip(2, ', '.join(info.levels) if info and info.reasoning else label)
        has_mtp = bool(info and info.embedded_mtp)
        item.setText(3, self.tr('Yes') if has_mtp else '—')
        item.setData(0, Qt.ItemDataRole.UserRole, has_mtp)
        if item is self.table.currentItem():
            self._update_actions()

    def _filter_rows(self) -> None:
        text = self.filter.text().strip().casefold()
        for name, item in self.rows.items():
            item.setHidden(text not in name.casefold())
        self._update_actions()

    def _selected(self) -> QTreeWidgetItem | None:
        item = self.table.currentItem()
        return item if item and item.isSelected() and not item.isHidden() else None

    def _update_actions(self) -> None:
        idle = self.job is None and self.servers.currentIndex() >= 0
        item = self._selected()
        mtp = bool(item and item.data(0, Qt.ItemDataRole.UserRole))
        self.servers.setEnabled(self.job is None)
        self.refresh_button.setEnabled(idle)
        self.delete_button.setEnabled(idle and self.have_inventory and item is not None)
        self.download_button.setEnabled(idle and bool(self.download_name.text().strip()))
        self.create_button.setEnabled(idle and self.have_inventory and mtp and bool(self.target.text().strip()))
        self.base_label.setText(item.text(0) if mtp else self.tr('Select a model with embedded MTP layers.'))

    def download(self) -> None:
        if not self.download_button.isEnabled():
            return
        name = self.download_name.text().strip()
        job = OllamaModelPullThread(self.profiles[self.servers.currentIndex()], [name])
        self.job = job
        self.status.setText(self.tr('Downloading {model}…').format(model=name))
        job.progress_changed.connect(self._progress)
        job.pull_succeeded.connect(self._pulled)
        job.pull_failed.connect(self._pull_failed)
        job.finished.connect(self._finished)
        self._update_actions()
        job.startPull()

    def _progress(self, profile_id: str, percent: int, model: str) -> None:
        self.status.setText(self.tr('Downloading {model} · {percent}%').format(model=model, percent=percent))

    def _pulled(self, profile_id: str, installed: list[str], downloaded: list[str]) -> None:
        name = (downloaded or installed)[0]
        if self.download_name.text().strip() == name:
            self.download_name.clear()
        self._changed(name)

    def _pull_failed(self, profile_id: str, error: str) -> None:
        self._failed(error)

    def delete_selected(self) -> None:
        item = self._selected()
        if not self.delete_button.isEnabled() or item is None:
            return
        name = item.text(0)
        prompt = self.tr('Delete {model} from {server}?').format(
            model=name, server=self.servers.currentText(),
        )
        buttons = QMessageBox.StandardButton
        if QMessageBox.question(self, self.tr('Delete model'), prompt, buttons.Yes | buttons.No, buttons.No) == buttons.Yes:
            self.status.setText(self.tr('Deleting {model}…').format(model=name))
            self._start(OllamaLibraryJob(self.profiles[self.servers.currentIndex()], 'delete', model=name))

    def create_mtp(self) -> None:
        if not self.create_button.isEnabled():
            return
        name = self.target.text().strip()
        self.status.setText(self.tr('Creating {model}…').format(model=name))
        self._start(OllamaLibraryJob(self.profiles[self.servers.currentIndex()], 'create',
                                     model=self._selected().text(0), target=name, tokens=self.tokens.value()))

    def _changed(self, model: str) -> None:
        self.reload_after_job = True
        self.select_after_reload = model
        self.notice = self.tr('Model ready: {model}').format(model=model) if model else self.tr('Model deleted.')

    def _failed(self, error: str) -> None:
        self.notice = ''
        for name, item in self.rows.items():
            if item.text(2) == '…':
                self._inspected(name, '', None)
        self.status.setText(self.tr('Ollama request failed: {error}').format(error=error))

    def _inventory_complete(self) -> None:
        self.status.setText(self.notice or self.tr('Installed models: {count}').format(count=len(self.rows)))
        self.notice = ''

    def _finished(self) -> None:
        self.job = None
        if self.reload_after_job:
            self.reload_after_job = False
            self.refresh()
        else:
            self._update_actions()
