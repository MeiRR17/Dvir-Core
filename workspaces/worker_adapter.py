"""C002 Worker v1: private local journal for an admitted synthetic fixture.

No listener, scheduler, shell, provider call, or enrollment authority. The
trusted Core adapter must authenticate the peer and supply current local
policy. Never open the central registry database as this journal.
"""
import hashlib
import json
import math
import os
import platform
import re
import uuid

from registry import configure, transaction

ACTIVE = ('leased', 'running')
MAX_ROUNDS = 10000


def _id(value):
    if not isinstance(value, str) or str(uuid.UUID(value)) != value:
        raise ValueError('invalid UUID')
    return value


def _time(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError('invalid clock')
    return value


def _generation(value):
    if type(value) is not int or not 1 <= value <= 2**53-1:
        raise ValueError('invalid fence')
    return value


def _digest(value):
    return hashlib.sha256(value).hexdigest()


class WorkerJournal:
    def __init__(self, db, device_id, authorize, *, stop_authorize=None):
        self.db, self.device_id, self.authorize = db, _id(device_id), authorize
        self.stop_authorize = stop_authorize
        configure(db)
        with transaction(db):
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
            if tables and tables != {'worker_identity', 'worker_runs', 'worker_events'}:
                raise ValueError('not a worker journal')
            db.execute('CREATE TABLE IF NOT EXISTS worker_identity (device TEXT PRIMARY KEY, heartbeat REAL, clock REAL)')
            db.execute('''CREATE TABLE IF NOT EXISTS worker_runs (
                run_id TEXT PRIMARY KEY, project TEXT NOT NULL, request_id TEXT NOT NULL UNIQUE,
                generation INTEGER NOT NULL, fingerprint TEXT NOT NULL, deadline REAL NOT NULL,
                lease_until REAL NOT NULL, rounds INTEGER NOT NULL, done INTEGER NOT NULL,
                checkpoint TEXT NOT NULL, state TEXT NOT NULL)''')
            db.execute('''CREATE TABLE IF NOT EXISTS worker_events (
                run_id TEXT REFERENCES worker_runs(run_id), seq INTEGER, state TEXT, done INTEGER,
                observed_at REAL, PRIMARY KEY(run_id, seq))''')
            rows = db.execute('SELECT device FROM worker_identity').fetchall()
            if rows and rows != [(self.device_id,)]:
                raise PermissionError('journal belongs to another device')
            if not rows:
                self._allow(None, 'enroll')
            elif not self._permitted(None, 'enroll'):
                self._allow_stop(None, None, None, 'recover')
            columns = {r[1] for r in db.execute('PRAGMA table_info(worker_identity)')}
            if columns == {'device', 'heartbeat'}:
                db.execute('ALTER TABLE worker_identity ADD COLUMN clock REAL')
                db.execute("""UPDATE worker_identity SET clock=MAX(
                    COALESCE(heartbeat,0),
                    COALESCE((SELECT MAX(observed_at) FROM worker_events),0))""")
                # Old renewal timestamps were not persisted. Never resume old active leases.
                for run_id, done in db.execute("SELECT run_id,done FROM worker_runs WHERE state IN ('leased','running')").fetchall():
                    db.execute("UPDATE worker_runs SET state='interrupted' WHERE run_id=?", (run_id,))
                    self._event(run_id,'interrupted',done,db.execute('SELECT clock FROM worker_identity').fetchone()[0])
            elif columns != {'device','heartbeat','clock'}:
                raise ValueError('unknown worker identity schema')
            db.execute('INSERT OR IGNORE INTO worker_identity(device,heartbeat,clock) VALUES (?,NULL,NULL)', (self.device_id,))

    def _permitted(self, project, operation):
        try:
            return self.authorize(self.device_id, project, operation) is True
        except Exception:
            return False

    def _allow(self, project, operation):
        if not self._permitted(project, operation):
            raise PermissionError('local policy denied')

    def _allow_stop(self, project, run_id, generation, operation):
        # Trusted composition root supplies independent stop-only authority.
        try:
            allowed = self.stop_authorize(self.device_id, project, run_id, generation, operation) is True
        except Exception:
            allowed = False
        if not allowed:
            raise PermissionError('stop authority denied')

    def _clock(self, now, *, safety=False):
        # Inside write transaction. Never resurrect a lease on observed rollback.
        _time(now)
        old = self.db.execute('SELECT clock FROM worker_identity').fetchone()[0]
        rollback = old is not None and now < old
        if rollback and not safety:
            raise ValueError('clock moved backwards')
        effective = max(now, old) if old is not None else now
        self.db.execute('UPDATE worker_identity SET clock=?', (effective,))
        return effective, rollback

    def _run(self, run_id, generation, operation):
        _id(run_id); _generation(generation)
        row = self.db.execute('''SELECT project,generation,deadline,lease_until,rounds,done,
                                 checkpoint,state FROM worker_runs WHERE run_id=?''', (run_id,)).fetchone()
        if not row or row[1] != generation:
            raise ValueError('unknown or stale run')
        if operation is not None:
            self._allow(row[0], operation)
        return row

    def _event(self, run_id, state, done, now):
        self.db.execute('''INSERT INTO worker_events SELECT ?,COALESCE(MAX(seq),0)+1,?,?,?
                           FROM worker_events WHERE run_id=?''', (run_id,state,done,now,run_id))

    def heartbeat(self, now):
        _time(now); self._allow(None, 'heartbeat')
        with transaction(self.db):
            self._clock(now)
            self.db.execute('UPDATE worker_identity SET heartbeat=?', (now,))
            busy = self.db.execute("SELECT 1 FROM worker_runs WHERE state IN ('leased','running') LIMIT 1").fetchone() is not None
        return {'device_id': self.device_id, 'observed_at': now, 'fresh_until': now+90,
                'state': 'busy' if busy else 'available', 'os': platform.system(),
                'arch': platform.machine(), 'logical_cpu': os.cpu_count(),
                'capabilities': ['fixture.sha256.v1']}

    def accept(self, *, device_id, run_id, project_id, request_id, generation, deadline, lease_until, action, args, now):
        """Persist an already-admitted ticket; no new Core job is created here."""
        if _id(device_id) != self.device_id:
            raise PermissionError('ticket belongs to another device')
        _id(run_id); _id(project_id); _id(request_id); _generation(generation)
        _time(now); _time(deadline); _time(lease_until)
        self._allow(project_id, 'accept')
        if action != 'fixture.sha256.v1' or not isinstance(args, dict) or set(args) != {'seed','rounds'}:
            raise ValueError('unsupported action or arguments')
        seed, rounds = args['seed'], args['rounds']
        if not isinstance(seed, str) or not re.fullmatch(r'fixture-[a-z0-9]{1,32}', seed) or type(rounds) is not int or not 1 <= rounds <= MAX_ROUNDS:
            raise ValueError('only bounded synthetic input is allowed')
        if not now < lease_until <= deadline or lease_until-now > 600 or deadline-now > 3600:
            raise ValueError('invalid or expired lease')
        fp = _digest(json.dumps([self.device_id,project_id,request_id,generation,deadline,lease_until,action,args],sort_keys=True,separators=(',',':')).encode())
        with transaction(self.db):
            self._allow(project_id, 'accept')
            self._clock(now)
            old = self.db.execute('SELECT fingerprint FROM worker_runs WHERE run_id=?', (run_id,)).fetchone()
            if old:
                if old[0] != fp: raise ValueError('conflicting replay')
                return False
            if self.db.execute('SELECT 1 FROM worker_runs WHERE request_id=?', (request_id,)).fetchone():
                raise ValueError('request already bound to another run')
            if self.db.execute("SELECT 1 FROM worker_runs WHERE state IN ('leased','running') LIMIT 1").fetchone():
                raise ValueError('worker busy')
            self.db.execute('INSERT INTO worker_runs VALUES (?,?,?,?,?,?,?,?,?,?,?)',
                            (run_id,project_id,request_id,generation,fp,deadline,lease_until,rounds,0,seed,'leased'))
            self._event(run_id,'leased',0,now)
            return True

    def renew(self, run_id, generation, *, lease_until, now):
        _time(now); _time(lease_until)
        with transaction(self.db):
            self._clock(now)
            row = self._run(run_id,generation,'renew')
            if row[7] not in ACTIVE or not now < row[3] or not row[3] <= lease_until <= row[2] or lease_until-now > 600:
                raise ValueError('cannot renew expired, terminal or shortened lease')
            self.db.execute('UPDATE worker_runs SET lease_until=? WHERE run_id=?', (lease_until,run_id))

    def advance(self, run_id, generation, *, now, batch=100):
        """Trusted local pump advances one bounded, atomic checkpoint."""
        _time(now)
        if type(batch) is not int or not 1 <= batch <= 1000: raise ValueError('invalid batch')
        with transaction(self.db):
            self._clock(now)
            row = self._run(run_id,generation,'execute')
            if row[7] not in ACTIVE: return row[7]
            done, checkpoint = row[5], row[6]
            if now >= min(row[2],row[3]): state = 'interrupted'
            else:
                n = min(batch,row[4]-done)
                for _ in range(n): checkpoint = _digest(checkpoint.encode())
                done += n
                state = 'succeeded' if done == row[4] else 'running'
            self.db.execute('UPDATE worker_runs SET done=?,checkpoint=?,state=? WHERE run_id=?', (done,checkpoint,state,run_id))
            self._event(run_id,state,done,now)
            return state

    def cancel(self, run_id, generation, *, now):
        """Stop the exact journal fixture, even after execution revocation."""
        return self._stop(run_id,generation,now=now,operation='cancel')

    def kill(self, run_id, generation, *, now):
        """Force-stop the bounded in-process fixture; no OS process exists."""
        return self._stop(run_id,generation,now=now,operation='kill')

    def _stop(self, run_id, generation, *, now, operation):
        _time(now)
        with transaction(self.db):
            row = self._run(run_id,generation,None)
            self._allow_stop(row[0],run_id,generation,operation)
            effective, _ = self._clock(now,safety=True)
            if row[7] not in ACTIVE: return row[7]
            self.db.execute("UPDATE worker_runs SET state='canceled' WHERE run_id=?", (run_id,))
            self._event(run_id,'canceled',row[5],effective)
            return 'canceled'

    def reconcile(self, *, now):
        """Local supervisor ONLY; never a remotely callable command.

        Only bounded in-process fixtures are supported. Expired, revoked,
        unverifiable or rollback-affected fixtures are interrupted atomically.
        Unexpired authorized checkpoints remain resumable under the same fence.
        """
        _time(now)
        with transaction(self.db):
            effective, rollback = self._clock(now,safety=True)
            count = 0
            for run_id, project, deadline, lease, done in self.db.execute(
                "SELECT run_id,project,deadline,lease_until,done FROM worker_runs WHERE state IN ('leased','running')"
            ).fetchall():
                if rollback or effective >= min(deadline,lease) or not self._permitted(project,'execute'):
                    self.db.execute("UPDATE worker_runs SET state='interrupted' WHERE run_id=?", (run_id,))
                    self._event(run_id,'interrupted',done,effective)
                    count += 1
            return count

    def status(self, run_id, generation, *, after=0):
        if type(after) is not int or not 0 <= after <= 2**53-1: raise ValueError('invalid cursor')
        with transaction(self.db):
            row = self._run(run_id,generation,'read')
            events = self.db.execute('SELECT seq,state,done,observed_at FROM worker_events WHERE run_id=? AND seq>? ORDER BY seq LIMIT 100', (run_id,after)).fetchall()
            artifact = None
            if row[7] == 'succeeded':
                artifact = {'media_type':'text/plain','text':row[6],'sha256':_digest(row[6].encode())}
            return {'run_id':run_id,'generation':generation,'state':row[7],'done':row[5],
                    'rounds':row[4],'artifact':artifact,'events':[
                        dict(zip(('seq','state','done','observed_at'),event)) for event in events]}
