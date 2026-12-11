"""Integration tests use synthetic files and an ephemeral loopback server."""
import http.client
import http.server
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard
from evidence_screenshots import archive_png
from evidence_store import EvidenceStore
from test_evidence_screenshots import PNG


class EvidenceHTTPTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        archive = self.root / "evidence-artifacts"
        archive.mkdir(mode=0o700)
        self.record = archive_png(archive, EvidenceStore(self.root / "evidence.sqlite"),
                                  "synthetic", "test", PNG, owner_approved=True)
        self.image = archive / self.record["artifact"]["path"]
        self.path = "/evidence-image?run=synthetic&id=" + self.record["evidence_id"]
        root_patch = patch.object(dashboard.r, "ROOT", self.root)
        root_patch.start()
        self.addCleanup(root_patch.stop)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.Handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.stop_server)

    def stop_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)

    def get(self, path, token=True, host=None):
        headers = {"X-CSRF": dashboard.TOKEN} if token else {}
        if host is not None:
            headers["Host"] = host
        conn = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        try:
            conn.request("GET", path, headers=headers)
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_real_page_contains_gallery(self):
        code, headers, body = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn(b'id="evidence-image"', body)
        self.assertIn("blob:", headers["Content-Security-Policy"])

    def test_authorized_image_response(self):
        code, headers, body = self.get(self.path)
        self.assertEqual((code, body), (200, PNG))
        self.assertEqual(headers["Content-Type"], "image/png")
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_missing_token_or_wrong_host(self):
        self.assertEqual(self.get(self.path, token=False)[0], 403)
        self.assertEqual(self.get(self.path, host="untrusted.example")[0], 403)

    def test_invalid_query_rejected(self):
        self.assertEqual(self.get(self.path + "&id=duplicate")[0], 404)
        self.assertEqual(self.get("/evidence-image?run=../bad&id=x")[0], 404)

    def test_tampered_file_rejected(self):
        self.image.write_bytes(PNG[:-1] + bytes([PNG[-1] ^ 1]))
        self.assertEqual(self.get(self.path)[0], 404)


if __name__ == "__main__":
    unittest.main()
