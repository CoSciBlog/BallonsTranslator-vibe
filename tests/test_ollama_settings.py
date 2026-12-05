import json
import os
import time
import unittest
from unittest.mock import patch

import httpx

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from qtpy.QtCore import QCoreApplication, QEvent, QLocale
from qtpy.QtTest import QTest
from qtpy.QtWidgets import QApplication, QMessageBox

from ballontranslator.ui.configpanel import ConfigPanel
from ballontranslator.utils.config import ModuleConfig, pcfg
from ballontranslator.utils.llm_profiles import default_profile


class OllamaSettingsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self) -> None:
        self.models = {
            'base:latest': {'thinking': {'values': [True, False]}, 'model_info': {
                'general.architecture': 'qwen35', 'qwen35.nextn_predict_layers': 1}},
            'inkling:IQ3_S': {'template': 'reasoning_effort <|content_thinking|>'},
            'other:latest': {},
        }
        self.requests = []
        client_type = httpx.Client
        fake = httpx.MockTransport(self.serve)
        network = patch.object(httpx, 'Client', side_effect=lambda **kw: client_type(transport=fake, **kw))
        network.start()
        self.addCleanup(network.stop)
        profile = default_profile('Ollama')
        profile.base_url = 'http://localhost:11434/example/v1'
        config = patch.object(pcfg, 'module', ModuleConfig(llm_profiles=[profile]))
        config.start()
        self.addCleanup(config.stop)
        self.window = ConfigPanel()
        self.page = self.window.ollama_panel
        self.assertFalse(self.requests)
        self.window.showConfigDialog('ollama')
        self.wait_idle()

    def tearDown(self) -> None:
        self.wait_idle()
        self.window.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()

    def serve(self, request: httpx.Request) -> httpx.Response:
        prefix = '/example/api/'
        self.assertTrue(request.url.path.startswith(prefix))
        path = request.url.path[len(prefix):]
        data = json.loads(request.content or b'{}')
        self.requests.append((request.method, path, data))
        name = data.get('model', '')
        canonical = name if ':' in name else name + ':latest'
        if path == 'tags':
            return httpx.Response(200, json={'models': [
                {'name': tag, 'size': 2**30, 'digest': tag} for tag in self.models
            ]})
        if path == 'show':
            if canonical not in self.models:
                return httpx.Response(404, json={'error': 'missing'})
            return httpx.Response(200, json=self.models[canonical])
        if path == 'create':
            self.models[canonical] = self.models[data['from']]
            return httpx.Response(200, json={'status': 'success'})
        if path == 'delete' and request.method == 'DELETE':
            del self.models[canonical]
            return httpx.Response(200)
        if path == 'pull':
            if name == 'interrupted':
                return httpx.Response(200, text='{"total":10,"completed":5}\n')
            self.models[canonical] = {}
            return httpx.Response(200, text='{"total":10,"completed":5}\n{"status":"success"}\n')
        return httpx.Response(400)

    def wait_idle(self) -> None:
        deadline = time.monotonic() + 6
        while self.page.job is not None and time.monotonic() < deadline:
            QTest.qWait(10)
        self.assertIsNone(self.page.job, self.page.status.text())

    def test_inventory_reasoning_size_filter_and_refresh(self) -> None:
        self.assertEqual(self.page.rows['inkling:IQ3_S'].text(2), 'Yes')
        self.assertEqual(self.page.rows['base:latest'].text(1), QLocale().formattedDataSize(2**30, 1))
        self.assertEqual(self.page.rows['other:latest'].text(2), 'Unreported')
        self.page.table.setCurrentItem(self.page.rows['base:latest'])
        self.page.filter.setText('inkling')
        self.assertFalse(self.page.delete_button.isEnabled())
        self.requests.clear()
        self.page.refresh_button.click()
        self.wait_idle()
        self.assertEqual(self.requests, [('GET', 'tags', {})])

    def test_create_requires_mtp_and_new_tag_then_delete_requires_confirmation(self) -> None:
        self.page.target.setText('base')
        self.page.table.setCurrentItem(self.page.rows['other:latest'])
        self.assertFalse(self.page.create_button.isEnabled())
        self.page.table.setCurrentItem(self.page.rows['base:latest'])
        self.page.create_button.click()
        self.wait_idle()
        self.assertIn('already exists', self.page.status.text())
        self.assertFalse(any(path == 'create' for _, path, _ in self.requests))
        self.page.target.setText('new:mtp')
        self.page.tokens.setValue(2)
        self.page.create_button.click()
        self.wait_idle()
        self.assertIn(('POST', 'create', {
            'model': 'new:mtp', 'from': 'base:latest', 'stream': False, 'parameters': {'draft_num_predict': 2},
        }), self.requests)
        self.assertEqual(self.page.table.currentItem().text(0), 'new:mtp')
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.No):
            self.page.delete_button.click()
        self.assertIn('new:mtp', self.models)
        with patch.object(QMessageBox, 'question', return_value=QMessageBox.StandardButton.Yes):
            self.page.delete_button.click()
        self.wait_idle()
        self.assertNotIn('new:mtp', self.page.rows)
        self.assertIn('base:latest', self.page.rows)

    def test_pull_refreshes_inventory_only_after_success(self) -> None:
        self.page.download_name.setText('interrupted')
        self.page.download_button.click()
        self.wait_idle()
        self.assertIn('before confirming success', self.page.status.text())
        self.page.download_name.setText('new-download')
        self.page.download_button.click()
        self.wait_idle()
        self.assertIn('new-download:latest', self.page.rows)
        self.assertEqual(self.page.table.currentItem().text(0), 'new-download:latest')

    def test_modified_base_is_checked_again_before_creation(self) -> None:
        self.page.table.setCurrentItem(self.page.rows['base:latest'])
        self.page.target.setText('new:mtp')
        self.models['base:latest'] = {}
        self.page.create_button.click()
        self.wait_idle()
        self.assertIn('does not report embedded MTP', self.page.status.text())
        self.assertNotIn('new:mtp', self.models)
