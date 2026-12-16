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
