import tempfile
import unittest
from pathlib import Path

from medtech_logs import (clear_db, fingerprint, ingest, init_db, parse_bytes,
                          read_events, recurrence, safe_csv)

ROOT = Path(__file__).resolve().parents[1]


class MedTechTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.db = Path(self.tmp.name) / 'test.sqlite3'
        init_db(self.db)

    def test_text_formats_and_levels(self):
        rows = parse_bytes(b'2026-12-01 10:00:00 [WARN] disk full\n'
                           b'2026-12-01T10:00:00+01:00 ERR timeout\n'
                           b'unstructured text\n')
        self.assertEqual([r[2] for r in rows], ['WARNING', 'ERROR', 'UNKNOWN'])
        self.assertEqual(rows[1][1], '2026-12-01T09:00:00.000+00:00')
        self.assertIsNone(rows[2][1])

    def test_jsonl(self):
        rows = parse_bytes(b'{"timestamp":"2026-12-01T10:00:00Z",'
                           b'"level":"fatal","message":"power loss"}\n')
        self.assertEqual(rows[0][2:4], ('CRITICAL', 'Alimentación'))

    def test_reject_invalid(self):
        for raw in (b'', b'  \n', b'\x00\x01', b'\xff', b'x' * (5*1024*1024+1)):
            with self.subTest(raw_len=len(raw)):
                with self.assertRaises(ValueError):
                    parse_bytes(raw)

    def test_fingerprint(self):
        self.assertEqual(fingerprint('Disk usage 88 percent'),
                         fingerprint('Disk usage 91 percent'))
        self.assertNotEqual(fingerprint('error E104'), fingerprint('error E105'))

    def test_ingest_duplicate_and_equipment(self):
        raw = b'2026-12-01 09:00:00 INFO test\n'
        self.assertEqual(ingest(self.db, 'LAB-1', 'a.log', raw), 1)
        self.assertEqual(ingest(self.db, 'LAB-1', 'b.log', raw), 0)
        self.assertEqual(ingest(self.db, 'LAB-2', 'b.log', raw), 1)
        self.assertEqual(len(read_events(self.db)), 2)

    def test_demo_recurrences(self):
        for file in sorted((ROOT / 'demo').glob('*.log')):
            ingest(self.db, file.stem, file.name, file.read_bytes())
        rows = read_events(self.db)
        self.assertEqual(len(rows), 18)
        groups = recurrence(rows)
        self.assertEqual(len(groups), 6)
        self.assertTrue(all(g['count'] == 2 for g in groups))
        self.assertEqual(recurrence(rows, 3), [])

    def test_csv_and_delete(self):
        self.assertIn("'=1+1", safe_csv([{'message': '=1+1'}]))
        ingest(self.db, 'LAB', 'a.log', b'unstructured text')
        clear_db(self.db)
        self.assertEqual(read_events(self.db), [])


if __name__ == '__main__':
    unittest.main()
