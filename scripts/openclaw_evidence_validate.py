"""Strict acceptance gate for the synthetic IEA extraction fixture."""
import json
import sys


def validate(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate key')
            result[key] = value
        return result
    try:
        data = json.loads(raw, object_pairs_hook=unique)
    except (ValueError, TypeError):
        return ['invalid_raw_json']
    if not isinstance(data, dict):
        return ['not_object']
    errors = []
    if set(data) != {'source_id', 'date', 'decision', 'implementation_status'}:
        errors.append('schema_mismatch')
    for key, expected in [('source_id', 'S1'), ('date', '2025-01-02'), ('implementation_status', 'unknown')]:
        if data.get(key) != expected:
            errors.append(key + '_mismatch')
    if data.get('decision') not in ('הקמת ועדה', 'החלטה להקים ועדה.'):
        errors.append('decision_mismatch')
    return errors


if __name__ == '__main__':
    errors = validate(sys.stdin.read())
    print(json.dumps({'ok': not errors, 'errors': errors}))
    sys.exit(bool(errors))
