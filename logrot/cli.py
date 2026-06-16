'''Command line front end for the log rotator.'''

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from logrot.rotate import RotationError, plan_rotation, prune, rotate
from logrot.store import Ledger

DEFAULT_MAX_BYTES = 10 * 1024 * 1024
DEFAULT_KEEP = 7


def build_parser() -> argparse.ArgumentParser:
    '''Return the parser used by the console entry point.'''
    parser = argparse.ArgumentParser(
        prog='logrot',
        description='Rotate nginx access logs by size and gzip closed files.',
    )
    parser.add_argument('--dir', required=True, type=Path, help='directory to scan')
    parser.add_argument('--pattern', default='access.log', help='glob inside --dir')
    parser.add_argument('--max-bytes', type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument('--keep', type=int, default=DEFAULT_KEEP)
    parser.add_argument('--db', type=Path, default=Path('logrot.sqlite3'))
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--json', action='store_true', dest='as_json')
    return parser


def collect(directory: Path, pattern: str) -> list[Path]:
    '''List regular files in *directory* matching *pattern*.'''
    if not directory.is_dir():
        raise RotationError(f'not a directory: {directory}')
    return sorted(path for path in directory.glob(pattern) if path.is_file())


def run(args: argparse.Namespace) -> int:
    '''Execute one rotation pass and return a process exit code.'''
    ledger = Ledger(args.db)
    report = []
    try:
        for source in collect(args.dir, args.pattern):
            plan = plan_rotation(source, args.max_bytes)
            entry = {
                'source': str(source),
                'size_bytes': plan.size_bytes,
                'rotated': False,
                'reason': plan.reason,
                'archive': None,
                'pruned': [],
            }
            if plan.should_rotate and not args.dry_run:
                rotation = rotate(source, ledger)
                entry['rotated'] = rotation is not None
                entry['archive'] = rotation.archive if rotation else None
                entry['pruned'] = [str(path) for path in prune(source, ledger, args.keep)]
            report.append(entry)
    finally:
        ledger.close()
    if args.as_json:
        print(json.dumps({'entries': report}, indent=2))
    else:
        for entry in report:
            print(f"{entry['source']}: {entry['reason']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    '''Parse arguments and run the pass, mapping failures to exit code 2.'''
    args = build_parser().parse_args(argv)
    try:
        return run(args)
    except RotationError as exc:
        print(f'logrot: {exc}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
