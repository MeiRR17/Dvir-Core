import json
import unittest
from openclaw_evidence_validate import validate


class EvidenceAcceptance(unittest.TestCase):
    def test_cases(self):
        base = {'source_id': 'S1', 'date': '2025-01-02', 'decision': 'הקמת ועדה', 'implementation_status': 'unknown'}
        cases = [
            ('valid', json.dumps(base), []),
            ('wrong source', json.dumps(dict(base, source_id='מקור S1')), ['source_id_mismatch']),
            ('invented implementation', json.dumps(dict(base, implementation_status='completed')), ['implementation_status_mismatch']),
            ('markdown', '```json\n' + json.dumps(base) + '\n```', ['invalid_raw_json']),
            ('duplicate', '{"source_id":"S1","source_id":"S2"}', ['invalid_raw_json']),
            ('extra field', json.dumps(dict(base, extra=1)), ['schema_mismatch']),
            ('array', '[]', ['not_object']),
        ]
        for name, raw, expected in cases:
            with self.subTest(name=name):
                self.assertEqual(validate(raw), expected)


if __name__ == '__main__':
    unittest.main()
