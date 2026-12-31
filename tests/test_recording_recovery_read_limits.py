"""Synthetic regression tests for bounded recovery snapshots."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from jodiag import recording_recovery as recovery


class RecoveryReadLimitsTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        logger = recovery.logger
        self.head = self.root / "session.json"
        self.head.write_text(json.dumps({
            "schema": logger.SCHEMA,
            "test_scope": logger.ENDURANCE_SCOPE,
            "storage": logger.SEGMENT_FORMAT,
            "segment_rows": logger.REHEARSAL_SEGMENT_ROWS,
            "kind": "simulation",
        }), encoding="utf-8")
        self.segment = self.root / "measurements-0001.jsonl"
        self.segment.write_bytes(b"{}\npartial")
        self.events = self.root / "events.jsonl"
        self.events.write_bytes(b"{}\n")
        self.limits = {self.head: 64 * 1024, self.segment: 2 * 1024 * 1024,
                       self.events: 4 * 1024 * 1024}

    def inspect_reads(self, change=None):
        original_open = Path.open
        reads = []
        limits = self.limits

        def tracked_open(path, mode="r", *args, **kwargs):
            stream = original_open(path, mode, *args, **kwargs)
            if path not in limits or mode != "rb":
                return stream
            original_read = stream.read

            def bounded_read(size=-1):
                self.assertGreaterEqual(size, 0)
                self.assertLessEqual(size, limits[path])
                reads.append(path)
                if change is not None:
                    change(path)
                return original_read(size)

            stream.read = bounded_read
            return stream

        with patch.object(Path, "open", tracked_open), \
                patch.object(recovery.logger, "analyze", return_value=({}, [])), \
                patch.object(recovery.logger, "read_measurements", return_value=([], [])):
            report, _ = recovery.review(self.root)
        return report, reads

    def test_exact_limits_and_verification_reads_preserve_originals(self):
        for path, limit in self.limits.items():
            path.write_bytes(path.read_bytes().ljust(limit, b" "))
        originals = {path: path.read_bytes() for path in self.limits}
        report, reads = self.inspect_reads()
        for path, data in originals.items():
            self.assertEqual(reads.count(path), 2)
            self.assertEqual(path.read_bytes(), data)
        self.assertFalse(report["recovery"]["originals_modified"])

    def test_oversized_sources_are_rejected_before_reading(self):
        for target, limit in self.limits.items():
            with self.subTest(source=target.name):
                original = target.read_bytes()
                target.write_bytes(b"x" * (limit + 1))
                with self.assertRaisesRegex(ValueError, "Invalid source file"):
                    self.inspect_reads(lambda path: self.assertNotEqual(path, target))
                self.assertEqual(target.stat().st_size, limit + 1)
                target.write_bytes(original)

    def test_growth_during_read_is_rejected(self):
        for target, limit in self.limits.items():
            with self.subTest(source=target.name):
                original = target.read_bytes()

                def grow(path):
                    if path == target:
                        with path.open("ab") as stream:
                            stream.write(b"x" * limit)

                with self.assertRaisesRegex(ValueError, "Recording changed"):
                    self.inspect_reads(grow)
                self.assertEqual(target.stat().st_size, len(original) + limit)
                target.write_bytes(original)

    def test_truncation_during_read_is_rejected(self):
        def truncate(path):
            if path == self.segment:
                path.write_bytes(b"")

        with self.assertRaisesRegex(ValueError, "Recording changed"):
            self.inspect_reads(truncate)

    def test_identical_replacement_between_passes_is_rejected(self):
        replacement = self.root / "replacement"
        replacement.write_bytes(self.head.read_bytes())

        def replace(path):
            if path == self.events and replacement.exists():
                replacement.replace(self.head)

        with self.assertRaisesRegex(ValueError, "Recording changed"):
            self.inspect_reads(replace)
