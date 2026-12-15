import hashlib
import sqlite3
import tempfile
import unittest
import uuid
from pathlib import Path
from worker_adapter import WorkerJournal


def uid(): return str(uuid.uuid4())


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name)/'journal.sqlite'
        self.device, self.project, self.run, self.request = (uid() for _ in range(4))
        self.revoked = False
        self.db = sqlite3.connect(self.path)
        self.worker = WorkerJournal(self.db,self.device,self.policy)
        self.ticket = dict(run_id=self.run,project_id=self.project,request_id=self.request,
                           generation=1,deadline=300,lease_until=200,action='fixture.sha256.v1',
                           args={'seed':'fixture-test','rounds':11},now=100)

    def policy(self, device, project, operation):
        return not self.revoked and device == self.device and project in (None,self.project)

    def tearDown(self):
        self.db.close(); self.tmp.cleanup()

    def accept(self, **changes): return self.worker.accept(**(self.ticket | changes))
    def status(self, after=0): return self.worker.status(self.run,1,after=after)

    def test_heartbeat(self):
        self.assertEqual(self.worker.heartbeat(100)['state'],'available')
        self.accept()
        self.assertEqual(self.worker.heartbeat(101)['state'],'busy')
        with self.assertRaises(ValueError): self.worker.heartbeat(99)

    def test_persistent_checkpoint_and_replay(self):
        self.assertTrue(self.accept()); self.assertFalse(self.accept())
        self.assertEqual(self.worker.advance(self.run,1,now=101,batch=5),'running')
        self.db.close(); self.db=sqlite3.connect(self.path)
        self.worker=WorkerJournal(self.db,self.device,self.policy)
        self.assertEqual(self.status()['done'],5)
        self.assertEqual(self.worker.advance(self.run,1,now=102,batch=6),'succeeded')
        expected='fixture-test'
        for _ in range(11): expected=hashlib.sha256(expected.encode()).hexdigest()
        result=self.status(2)
        self.assertEqual(result['artifact']['text'],expected)
        self.assertEqual(result['artifact']['sha256'],hashlib.sha256(expected.encode()).hexdigest())
        self.assertEqual([e['seq'] for e in result['events']],[3])
        self.assertEqual(self.worker.advance(self.run,1,now=103),'succeeded')
        self.assertEqual(len(self.status()['events']),3)

    def test_duplicate_and_conflict(self):
        self.accept()
        with self.assertRaises(ValueError): self.accept(run_id=uid())
        with self.assertRaises(ValueError): self.accept(args={'seed':'fixture-other','rounds':11})
        with self.assertRaises(ValueError): self.accept(run_id=uid(),request_id=uid())

    def test_policy_and_wrong_device(self):
        with self.assertRaises(PermissionError): self.accept(project_id=uid())
        self.accept(); self.revoked=True
        for call in (lambda:self.worker.advance(self.run,1,now=101),self.status,
                     lambda:self.worker.heartbeat(101),lambda:self.worker.cancel(self.run,1,now=101)):
            with self.assertRaises(PermissionError): call()
        self.revoked=False
        with self.assertRaises(PermissionError): WorkerJournal(self.db,uid(),lambda *args:True)

    def test_expired_lease_and_fence(self):
        self.accept()
        with self.assertRaises(ValueError): self.worker.advance(self.run,2,now=101)
        self.worker.renew(self.run,1,lease_until=220,now=150)
        with self.assertRaises(ValueError): self.worker.renew(self.run,1,lease_until=240,now=220)
        self.assertEqual(self.worker.advance(self.run,1,now=220),'interrupted')
        self.assertIsNone(self.status()['artifact'])
        with self.assertRaises(ValueError): self.worker.renew(self.run,1,lease_until=250,now=221)

    def test_cancel_is_terminal(self):
        self.accept(); self.worker.advance(self.run,1,now=101,batch=2)
        self.assertEqual(self.worker.cancel(self.run,1,now=102),'canceled')
        self.assertEqual(self.worker.advance(self.run,1,now=103),'canceled')
        self.assertIsNone(self.status()['artifact'])
        self.assertEqual(self.status()['done'],2)

    def test_reject_unbounded_actions(self):
        for changes in (dict(action='shell'),dict(args={'seed':'secret','rounds':11}),
                        dict(args={'seed':'fixture-test','rounds':10001}),dict(generation=True),
                        dict(lease_until=100),dict(now=float('nan'))):
            with self.assertRaises(ValueError): self.accept(**changes)

    def test_refuse_other_database(self):
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE projects(id TEXT)')
            with self.assertRaises(ValueError): WorkerJournal(db,self.device,self.policy)
        finally: db.close()


if __name__ == '__main__': unittest.main()
