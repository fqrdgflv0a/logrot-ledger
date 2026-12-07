import unittest
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

from logrot.cli import build_parser, main
from logrot.rotate import RotationError, plan_rotation, prune, rotate
from logrot.store import Ledger

FIXED = datetime(2024, 1, 17, 9, 45, 0, tzinfo=timezone.utc)


class PlanRotationTest(unittest.TestCase):
    def test_missing_file_is_skipped(self):
        with TemporaryDirectory() as tmp:
            plan = plan_rotation(Path(tmp) / 'access.log', 1024)
        self.assertFalse(plan.should_rotate)
        self.assertEqual(plan.reason, 'missing')

    def test_empty_file_is_skipped(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'access.log'
            path.write_bytes(b'')
            plan = plan_rotation(path, 1024)
        self.assertEqual(plan.reason, 'empty')

    def test_below_threshold(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'access.log'
            path.write_bytes(b'x' * 10)
            plan = plan_rotation(path, 1024)
        self.assertFalse(plan.should_rotate)
        self.assertEqual(plan.reason, 'below-threshold')

    def test_threshold_reached(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'access.log'
            path.write_bytes(b'x' * 2048)
            plan = plan_rotation(path, 1024)
        self.assertTrue(plan.should_rotate)

    def test_zero_threshold_rejected(self):
        with self.assertRaises(RotationError):
            plan_rotation(Path('access.log'), 0)


class RotateTest(unittest.TestCase):
    def test_rotate_writes_archive_and_truncates(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            source.write_bytes(b'line\n' * 100)
            with Ledger(root / 'ledger.sqlite3') as ledger:
                rotation = rotate(source, ledger, now=FIXED)
                self.assertIsNotNone(rotation)
                self.assertTrue(Path(rotation.archive).exists())
                self.assertEqual(source.read_bytes(), b'')
                self.assertEqual(ledger.total_bytes(), 500)
                self.assertEqual(len(ledger.archives_for(str(source))), 1)

    def test_empty_source_is_not_archived(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            source.write_bytes(b'')
            with Ledger(root / 'ledger.sqlite3') as ledger:
                self.assertIsNone(rotate(source, ledger, now=FIXED))

    def test_collision_gets_numeric_suffix(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            with Ledger(root / 'ledger.sqlite3') as ledger:
                source.write_bytes(b'first')
                rotate(source, ledger, now=FIXED)
                source.write_bytes(b'second')
                second = rotate(source, ledger, now=FIXED)
            self.assertTrue(second.archive.endswith('Z.1.gz'))


class PruneTest(unittest.TestCase):
    def test_prune_keeps_newest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            with Ledger(root / 'ledger.sqlite3') as ledger:
                for minute in range(3):
                    source.write_bytes(f'chunk-{minute}'.encode())
                    rotate(source, ledger, now=FIXED.replace(minute=minute))
                removed = prune(source, ledger, 1)
                self.assertEqual(len(removed), 2)
                self.assertEqual(len(ledger.archives_for(str(source))), 1)

    def test_zero_keep_removes_all_archives(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            with Ledger(root / 'ledger.sqlite3') as ledger:
                source.write_bytes(b'payload')
                rotate(source, ledger, now=FIXED)
                removed = prune(source, ledger, 0)
                self.assertEqual(len(removed), 1)
                self.assertEqual(ledger.archives_for(str(source)), [])

    def test_negative_keep_rejected(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            with Ledger(root / 'ledger.sqlite3') as ledger:
                with self.assertRaises(RotationError):
                    prune(root / 'access.log', ledger, -1)


class CliTest(unittest.TestCase):
    def test_parser_defaults(self):
        args = build_parser().parse_args(['--dir', '/tmp'])
        self.assertEqual(args.keep, 7)
        self.assertEqual(args.max_bytes, 10485760)
        self.assertFalse(args.dry_run)

    def test_dry_run_leaves_file_untouched(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / 'access.log'
            source.write_bytes(b'y' * 4096)
            code = main(
                [
                    '--dir', str(root),
                    '--max-bytes', '1024',
                    '--db', str(root / 'ledger.sqlite3'),
                    '--dry-run',
                    '--json',
                ]
            )
            self.assertEqual(code, 0)
            self.assertEqual(source.stat().st_size, 4096)

    def test_missing_directory_exits_two(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            code = main(
                ['--dir', str(root / 'absent'), '--db', str(root / 'ledger.sqlite3')]
            )
        self.assertEqual(code, 2)
