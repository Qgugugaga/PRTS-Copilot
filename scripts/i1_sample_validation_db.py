"""Read activity counters from the exclusively isolated I1 validation instance."""
import argparse
from contextlib import closing
from datetime import UTC, datetime
import json
import sys
import time

from i1_validate_desktop import EXE, ROOT, WORK, isolated_postgres, metadata


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pid', type=int)
    parser.add_argument('samples', type=int, choices=range(1, 31))
    args = parser.parse_args()
    original = metadata(args.pid)
    if not original or original['path'].casefold() != str(EXE).casefold():
        raise SystemExit('Capture requires the known validation host PID')
    sys.path.insert(0, str(ROOT / 'services/core'))
    cluster, fields, password, _, driver = isolated_postgres(args.pid)
    path = WORK / 'g-stable-01/db-activity.jsonl'
    if not path.parent.is_dir():
        raise SystemExit('The stability batch does not exist')
    with path.open('x', encoding='utf-8') as stream:
        for index in range(args.samples):
            current = metadata(args.pid)
            if not current or current['created'] != original['created']:
                raise SystemExit('The validation host exited during activity sampling')
            if (cluster / 'postmaster.pid').read_text().splitlines()[:4] != fields[:4]:
                raise SystemExit('The isolated PostgreSQL process changed')
            with closing(driver.connect(host='127.0.0.1', port=int(fields[3]), dbname='prts_i1', user='prts_admin',
                                        password=password, autocommit=True, connect_timeout=2,
                                        options='-c default_transaction_read_only=on -c statement_timeout=1000')) as conn:
                row = conn.execute(
                    "SELECT count(*), count(*) FILTER (WHERE state = 'active'), "
                    "count(*) FILTER (WHERE xact_start IS NOT NULL) FROM pg_stat_activity "
                    "WHERE backend_type = 'client backend' AND pid <> pg_backend_pid()").fetchone()
                record = {'utc': datetime.now(UTC).isoformat(), 'clients': row[0], 'active': row[1],
                          'transactions': row[2], 'core_log_bytes': (WORK / 'logs/core.jsonl').stat().st_size}
            stream.write(json.dumps(record) + '\n')
            stream.flush()
            if index + 1 < args.samples:
                time.sleep(60)
    print(f'Captured {args.samples} read-only activity samples')


if __name__ == '__main__':
    main()
