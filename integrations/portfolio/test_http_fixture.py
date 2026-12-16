"""Real loopback HTTP + Node fetch against the A0 adapter; synthetic only."""
import json
import shutil
import subprocess
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit
from integrations.portfolio.api import PortfolioAPI,response
from test_portfolio import catalog

class HttpFixtureTest(unittest.TestCase):
    def test_client_through_http(self):
        self.assertIsNotNone(shutil.which("node"),"Node required for HTTP integration fixture")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"catalog.json"
            path.write_text(json.dumps(catalog()))
            path.chmod(0o600)
            grants={"fixture-owner":{"gh:1","gh:2"},"fixture-limited":{"gh:1"}}
            def authorize(principal,project,op,target):
                if op=="portfolio.list":return principal in grants
                if op=="portfolio.read":return project in grants.get(principal,set())
                return False
            api=PortfolioAPI(path,authorize)
            class Handler(BaseHTTPRequestHandler):
                def log_message(self,*args):pass
                def do_GET(self):
                    # Fixture-only identity mapping, NOT authentication for real ingress.
                    # Never mount this handler in a live service.
                    principal={"fixture-owner":"fixture-owner","fixture-limited":"fixture-limited"}.get(self.headers.get("X-Fixture-Identity"))
                    route=urlsplit(self.path).path
                    base="/api/v2/portfolio"
                    if route==base: status,headers,body=response(api,principal)
                    elif route.startswith(base+"/"):status,headers,body=response(api,principal,unquote(route[len(base)+1:]))
                    else:status,headers,body=404,{"Content-Type":"application/json"},{"error":"unknown"}
                    payload=json.dumps(body).encode()
                    self.send_response(status)
                    for k,v in headers.items():self.send_header(k,v)
                    self.send_header("Content-Length",str(len(payload)))
                    self.end_headers();self.wfile.write(payload)
            srv=ThreadingHTTPServer(("127.0.0.1",0),Handler)
            thread=threading.Thread(target=srv.serve_forever,daemon=True);thread.start()
            try:
                script=Path(__file__).resolve().parents[2]/"dashboard-refine/tests/a10-portfolio-http.mjs"
                result=subprocess.run(["node",str(script),f"http://127.0.0.1:{srv.server_port}"],capture_output=True,text=True,timeout=20)
                self.assertEqual(result.returncode,0,result.stderr)
                self.assertIn("PASS real loopback HTTP",result.stdout)
            finally:
                srv.shutdown();srv.server_close();thread.join(timeout=5)
