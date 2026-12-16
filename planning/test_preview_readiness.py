"""Readiness regression: stale markers, early exit and full output buffer."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import uuid
from a5_local_preview_delivery import await_ready,supervised_preview

SHA="1"*40
MANIFEST="2"*64

FAKE="""import argparse,json,os,pathlib,sys,time
p=argparse.ArgumentParser()
p.add_argument('action');p.add_argument('root',type=pathlib.Path)
p.add_argument('--commit');p.add_argument('--ready-id')
a=p.parse_args()
state=a.root/('session-'+a.ready_id)
state.mkdir(mode=0o700)
# More than Darwin or Linux pipe capacity. A parent waiting without reading
# would deadlock before the atomic readiness marker is written.
sys.stderr.write('x'*1048576+'\\n');sys.stderr.flush()
info={'commit':a.commit,'launch_id':a.ready_id,'pid':os.getpid(),
      'manifest_sha256':'2'*64,'storage_state':str(state/'browser.json')}
tmp=state/'pending'
tmp.write_text(json.dumps(info));os.replace(tmp,state/'ready.json')
while True:time.sleep(1)
"""

class ReadinessProtocolTests(unittest.TestCase):
    def test_full_output_and_stale_marker(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            stale=root/("session-"+uuid.uuid4().hex);stale.mkdir()
            (stale/"ready.json").write_text("{}")
            script=root/"fixture.py";script.write_text(FAKE)
            with supervised_preview(script,root,SHA,{"manifest_sha256":MANIFEST},dict(os.environ)) as (info,diag):
                self.assertEqual(info["commit"],SHA)
                self.assertNotEqual(info["launch_id"],stale.name.removeprefix("session-"))
                self.assertIsNone(diag["exit"])
    def test_early_exit_is_not_readiness_timeout(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script=root/"fail.py";script.write_text("raise RuntimeError('fixture failure')")
            with self.assertRaisesRegex(RuntimeError,"exited before readiness.*RuntimeError"):
                with supervised_preview(script,root,SHA,{"manifest_sha256":MANIFEST},dict(os.environ)):
                    self.fail("exited process accepted")
    def test_wrong_launch_identity_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);script=root/"bad.py";script.write_text(FAKE.replace("'pid':os.getpid()","'pid':-1"))
            with self.assertRaisesRegex(RuntimeError,"readiness identity mismatch"):
                with supervised_preview(script,root,SHA,{"manifest_sha256":MANIFEST},dict(os.environ)):
                    self.fail("wrong process accepted")

    def test_numeric_shared_listener_has_no_reverse_dns(self):
        # Reproduce the precise stdlib blocking dependency, without depending
        # on the runner's DNS cache. Then exercise the real shared listener.
        code="""import sys,socket,tempfile
from pathlib import Path
from unittest.mock import patch
import http.server
from server import create_server,Handler
from pilot_backend import provision_fixture_grant
from workflows.contract import digest
from workflows.library import fixture
from integrations.portfolio.test_portfolio import catalog
import json,time
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp).resolve();state=root/'runs';cat=root/'catalog.json'
    cat.write_text(json.dumps(catalog()));cat.chmod(0o600)
    f=fixture();goal='Synthetic report'
    request={'workflow_id':f['id'],'workflow_version':f['version'],
             'definition_digest':digest(f),'input_digest':digest({'goal':goal}),
             'idempotency_key':'fixture-bind','inputs':{'goal':goal}}
    provision_fixture_grant(state,'a'*64,request,time.time()+60,integrated=True)
    with patch.object(socket,'getfqdn',side_effect=RuntimeError('resolver blocked')) as dns:
        try:http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler)
        except RuntimeError as exc:assert str(exc)=='resolver blocked'
        else:raise AssertionError('legacy stdlib unexpectedly skipped resolver')
        assert dns.call_count==1
        dns.reset_mock()
        with create_server(0,state,cat,'gh:1') as actual:
            assert actual.RequestHandlerClass is Handler
            assert actual.server_address[0]=='127.0.0.1'
            assert actual.server_name=='127.0.0.1'
            assert actual.server_port==actual.server_address[1] and actual.server_port>0
            with socket.create_connection(actual.server_address,timeout=2):pass
            dns.assert_not_called()
"""
        source=Path(__file__).resolve().parents[1]
        env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",
                 PYTHONPATH=os.pathsep.join(str(source/p) for p in ("dashboard",".","integrations/mcp","integrations/portfolio")))
        p=subprocess.run([sys.executable,"-c",code],env=env,timeout=10,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stderr)
