"""Pure validation contract; no execution or network side effects."""
import uuid

MODELS = frozenset({'ollama/qwen3.5:27b'})
STATES = {'queued': {'running', 'cancelled'}, 'running': {'succeeded', 'failed', 'cancelled', 'timed_out'}, 'succeeded': set(), 'failed': set(), 'cancelled': set(), 'timed_out': set()}

def validate_job(job):
    if type(job) is not dict or set(job) != {'job_id', 'model', 'prompt', 'timeout_seconds'}:
        raise ValueError('invalid job schema')
    if type(job['job_id']) is not str or str(uuid.UUID(job['job_id'])) != job['job_id']:
        raise ValueError('invalid job id')
    if type(job['model']) is not str or job['model'] not in MODELS:
        raise ValueError('model not allowed')
    if type(job['prompt']) is not str or not job['prompt'].strip() or len(job['prompt'].encode('utf-8')) > 16384:
        raise ValueError('invalid prompt size')
    if type(job['timeout_seconds']) is not int or not 5 <= job['timeout_seconds'] <= 180:
        raise ValueError('invalid timeout')
    return dict(job)

def validate_transition(old, new):
    if old not in STATES or new not in STATES[old]:
        raise ValueError('invalid transition')
    return new
