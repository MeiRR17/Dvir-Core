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
        self.stop_allowed = True
        self.db = sqlite3.connect(self.path)
        self.worker = WorkerJournal(self.db,self.device,self.policy,stop_authorize=self.stop_policy)
        self.ticket = dict(device_id=self.device,run_id=self.run,project_id=self.project,request_id=self.request,
                           generation=1,deadline=300,lease_until=200,action='fixture.sha256.v1',
                           args={'seed':'fixture-test','rounds':11},now=100)

    def policy(self, device, project, operation):
        return not self.revoked and device == self.device and project in (None,self.project)

    def stop_policy(self, device, project, run, generation, operation):
        return self.stop_allowed and device == self.device and ((project,run,generation,operation) == (None,None,None,'recover') or (project == self.project and run == self.run and generation == 1 and operation in ('cancel','kill')))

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
        self.worker=WorkerJournal(self.db,self.device,self.policy,stop_authorize=self.stop_policy)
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
                     lambda:self.worker.heartbeat(101),lambda:self.worker.renew(self.run,1,lease_until=210,now=101)):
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

    def test_sec002_cancel_after_execution_revocation(self):
        self.accept()
        self.worker.advance(self.run,1,now=101,batch=2)
        self.revoked=True
        with self.assertRaises(PermissionError): self.worker.advance(self.run,1,now=102)
        self.assertEqual(self.worker.cancel(self.run,1,now=102),'canceled')
        with self.assertRaises(PermissionError): self.status()
        self.assertEqual(self.worker.cancel(self.run,1,now=103),'canceled')
        self.revoked=False
        self.assertEqual(self.status()['done'],2)
        self.assertEqual([e['state'] for e in self.status()['events']],['leased','running','canceled'])
        self.assertIsNone(self.status()['artifact'])
        self.assertEqual(self.worker.heartbeat(104)['state'],'available')

    def test_sec002_kill_after_reopen_revoked(self):
        self.accept()
        self.worker.advance(self.run,1,now=101,batch=1)
        self.revoked=True
        self.db.close(); self.db=sqlite3.connect(self.path)
        self.worker=WorkerJournal(self.db,self.device,self.policy,stop_authorize=self.stop_policy)
        self.assertEqual(self.worker.kill(self.run,1,now=102),'canceled')
        with self.assertRaises(PermissionError): self.worker.advance(self.run,1,now=103)
        self.revoked=False
        self.assertEqual(self.status()['done'],1)

    def test_stop_requires_exact_independent_authority(self):
        self.accept()
        self.stop_allowed=False
        for stop in (self.worker.cancel,self.worker.kill):
            with self.assertRaises(PermissionError): stop(self.run,1,now=101)
        self.stop_allowed=True
        for stop in (self.worker.cancel,self.worker.kill):
            with self.assertRaises(ValueError): stop(self.run,2,now=101)
            with self.assertRaises(ValueError): stop(uid(),1,now=101)
        self.worker.stop_authorize=lambda *args: 'yes'
        with self.assertRaises(PermissionError): self.worker.cancel(self.run,1,now=101)
        self.worker.stop_authorize=None
        with self.assertRaises(PermissionError): self.worker.kill(self.run,1,now=101)
        self.assertEqual(self.status()['state'],'leased')

    def test_wrong_device_ticket(self):
        with self.assertRaises(PermissionError): self.accept(device_id=uid())
        self.assertTrue(self.accept())

    def test_reconcile_expired_and_replay(self):
        self.accept()
        self.worker.advance(self.run,1,now=101,batch=2)
        self.assertEqual(self.worker.reconcile(now=199),0)
        self.assertEqual(self.worker.reconcile(now=200),1)
        self.assertEqual(self.worker.reconcile(now=201),0)
        self.assertEqual(self.status()['state'],'interrupted')
        self.assertEqual(self.status()['done'],2)
        with self.assertRaises(ValueError): self.worker.renew(self.run,1,lease_until=250,now=202)
        self.assertEqual(self.worker.advance(self.run,1,now=202),'interrupted')
        self.assertEqual(self.worker.heartbeat(203)['state'],'available')

    def test_reconcile_revocation_and_policy_failure(self):
        self.accept()
        self.revoked=True
        self.stop_allowed=False
        self.assertEqual(self.worker.reconcile(now=101),1)
        self.revoked=False
        self.assertEqual(self.status()['state'],'interrupted')
        self.accept(run_id=uid(),request_id=uid(),now=102)
        def unavailable(*args): raise OSError('policy offline')
        self.worker.authorize=unavailable
        self.assertEqual(self.worker.reconcile(now=103),1)

    def test_clock_rollback_cannot_extend_lease(self):
        self.accept()
        self.worker.renew(self.run,1,lease_until=220,now=150)
        self.db.close(); self.db=sqlite3.connect(self.path)
        self.worker=WorkerJournal(self.db,self.device,self.policy,stop_authorize=self.stop_policy)
        with self.assertRaises(ValueError): self.worker.advance(self.run,1,now=120)
        with self.assertRaises(ValueError): self.worker.renew(self.run,1,lease_until=230,now=120)
        self.assertEqual(self.worker.reconcile(now=120),1)
        self.assertEqual(self.status()['events'][-1]['observed_at'],150)
        self.assertEqual(self.status()['state'],'interrupted')

    def test_stop_works_despite_clock_rollback(self):
        self.accept()
        self.worker.advance(self.run,1,now=150,batch=2)
        self.revoked=True
        self.assertEqual(self.worker.kill(self.run,1,now=120),'canceled')
        self.revoked=False
        self.assertEqual(self.status()['events'][-1]['observed_at'],150)

    def test_legacy_active_lease_interrupted_on_migration(self):
        self.accept()
        self.worker.advance(self.run,1,now=101,batch=2)
        self.db.execute('ALTER TABLE worker_identity DROP COLUMN clock')
        self.db.commit()
        self.worker=WorkerJournal(self.db,self.device,self.policy,stop_authorize=self.stop_policy)
        self.assertEqual(self.status()['state'],'interrupted')
        self.assertEqual(self.status()['done'],2)
        self.assertEqual(self.worker.heartbeat(102)['state'],'available')

    def test_refuse_other_database(self):
        db=sqlite3.connect(':memory:')
        try:
            db.execute('CREATE TABLE projects(id TEXT)')
            with self.assertRaises(ValueError): WorkerJournal(db,self.device,self.policy)
        finally: db.close()


if __name__ == '__main__': unittest.main()
