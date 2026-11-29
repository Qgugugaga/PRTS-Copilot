"""Check the active validation EXE's unauthenticated and disallowed loopback behavior."""
from contextlib import closing
import http.client
import json
from pathlib import Path

from i1_validate_desktop import EXE, WORK, listeners, metadata, process_tree


def main():
    batch = WORK / 'g-stable-01'
    chronological = (batch / 'run-01/samples.jsonl').read_text(encoding='utf-8').splitlines()
    snapshot = json.loads(chronological[-1])
    host, = [row for row in snapshot['processes'] if Path(row['path']) == EXE]
    current = metadata(host['pid'])
    if not current or current['created'] != host['created']:
        raise SystemExit('The captured validation EXE has exited')
    children = process_tree(host['pid'])
    python_pids = {p['pid'] for p in children if Path(p['path']).name.casefold() == 'python.exe'}
    bindings = listeners(python_pids)
    if len(bindings) != 1 or bindings[0]['address'] != '127.0.0.1':
        raise SystemExit('The exclusively loopback Core listener could not be identified')
    port = bindings[0]['port']
    cases = [
        ('absent_credential', {}, 401, 'unauthorized'),
        ('different_credential', {'Authorization': 'Bearer invalid-synthetic-check'}, 401, 'unauthorized'),
        ('untrusted_host', {'Host': 'other.invalid'}, 403, 'origin_denied'),
        ('untrusted_origin', {'Origin': 'https://other.invalid'}, 403, 'origin_denied'),
    ]
    results = []
    for name, headers, expected, code in cases:
        with closing(http.client.HTTPConnection('127.0.0.1', port, timeout=2)) as client:
            client.request('GET', '/api/v1/health', headers=headers)
            response = client.getresponse()
            payload = json.loads(response.read(4096))
            if (response.status != expected or payload['code'] != code
                    or set(payload) != {'code', 'message', 'request_id'}
                    or response.getheader('Cache-Control') != 'no-store'
                    or 'invalid-synthetic-check' in str(payload)):
                raise RuntimeError(f'Unexpected integrated Core response for {name}')
            results.append({'case': name, 'received_status': response.status, 'received_code': payload['code']})
    with (batch / 'core-negative-requests.json').open('x', encoding='utf-8') as out:
        json.dump(results, out, indent=2)
    print(json.dumps(results))


if __name__ == '__main__':
    main()
