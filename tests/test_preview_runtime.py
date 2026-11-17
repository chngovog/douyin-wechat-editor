"""Portable runtime tests; opt-in browser runs are fresh headless local sessions."""
import base64
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import unittest

from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / 'skills' / 'douyin-wechat-editor' / 'scripts'
NODE = os.environ.get('NODE', 'node')


class PreviewRuntimeUnitTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which(NODE), 'Node is required for runtime tests')
    def test_portable_node_runtime_suite(self):
        result = subprocess.run([NODE, '--test', str(Path(__file__).with_suffix('.js'))],
                                capture_output=True, text=True, encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


@unittest.skipUnless(os.environ.get('RUN_BROWSER_TEST') == '1', 'opt-in headless browser tests')
class PreviewRuntimeBrowserTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='portable-preview-runtime-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        image = io.BytesIO()
        Image.new('RGB', (20, 20), 'navy').save(image, format='PNG')
        self.image_uri = 'data:image/png;base64,' + base64.b64encode(image.getvalue()).decode('ascii')

    def render(self, content, timeout_ms=None):
        html = self.root / 'page.html'
        report = self.root / 'layout.json'
        html.write_text('<!doctype html><meta name="viewport" content="width=device-width">' + content, encoding='utf-8')
        env = os.environ.copy()
        if timeout_ms is not None:
            env['ARTICLE_ASSET_TIMEOUT_MS'] = str(timeout_ms)
        result = subprocess.run([NODE, str(SCRIPTS / 'render_local_html_mobile.js'),
                                 '--layout-check', str(html), str(report)],
                                capture_output=True, text=True, encoding='utf-8', env=env, timeout=45)
        return result, json.loads(report.read_text(encoding='utf-8')) if report.exists() else None

    def test_layout_report_retains_hash_viewport_and_no_screenshot(self):
        result, report = self.render(f'<p>Local layout fixture</p><img src="{self.image_uri}">')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report['viewport_width'], 375)
        self.assertEqual(report['html_sha256'], hashlib.sha256((self.root / 'page.html').read_bytes()).hexdigest())
        self.assertTrue(report['asset_wait']['passed'])
        self.assertTrue(report['passed'])
        self.assertEqual(list(self.root.glob('*.png')), [])

    def test_stalled_asset_waits_fail_with_saved_specific_reports(self):
        for kind, content in (
            ('fonts', '<script>Object.defineProperty(document,"fonts",{value:{ready:new Promise(()=>{})}})</script>'),
            ('images', f'<img id="fixture" src="{self.image_uri}"><script>document.getElementById("fixture").decode=()=>new Promise(()=>{{}})</script>'),
        ):
            with self.subTest(kind=kind):
                result, report = self.render(content, timeout_ms=100)
                self.assertNotEqual(result.returncode, 0)
                self.assertIsNotNone(report, result.stderr)
                self.assertFalse(report['passed'])
                self.assertEqual(report['asset_wait'][kind + '_state'], 'timeout')
                self.assertIn(kind + '=timeout', result.stderr)

    def test_remote_asset_requests_are_aborted_before_reaching_server(self):
        requests = []

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                requests.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'not an image')

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            result, report = self.render(f'<img src="http://127.0.0.1:{server.server_port}/remote.png">')
            self.assertNotEqual(result.returncode, 0)
            self.assertIsNotNone(report, result.stderr)
            self.assertGreater(report['broken_images'], 0)
            self.assertEqual(requests, [])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2)


if __name__ == '__main__':
    unittest.main()
