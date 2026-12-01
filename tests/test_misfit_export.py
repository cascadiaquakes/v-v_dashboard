import csv
import io
import json
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

import numpy as np
import pandas as pd

from tools import export_misfit_metrics as exporter

SCRIPT = Path(__file__).resolve().parents[1] / "tools/export_misfit_metrics.py"
RECEIVER = "el_sf_body-090st100"


class MisfitExportTest(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.folder = Path(scratch.name)
        self.output = self.folder / "metrics.csv"

    def submission(self, label, start=0, end=240, phase=0):
        times = np.arange(start, end + 1, dtype=float)
        signal = np.sin(times * 0.2 + phase) + np.cos(times * 0.1)
        content = io.StringIO()
        writer = csv.writer(content)
        writer.writerow(["t", "x-disp", "x-vel", "y-disp", "y-vel", "z-disp", "z-vel"])
        writer.writerows((t, *(value + j for j in range(6))) for t, value in zip(times, signal))
        path = self.folder / f"{label}.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr(f"{label}/{RECEIVER}.csv", content.getvalue())
        return path, signal

    def export(self, paths, *options):
        reports = set(self.folder.glob("*.profile-*.json"))
        cmd = [sys.executable, str(SCRIPT), "--benchmark", "ttpv1", "--output", str(self.output),
               "--dt", "1", "--lowpass", "0", "--fmax", "0.4", "--profile"]
        for path in paths:
            cmd.extend(("--dataset", str(path)))
        result = subprocess.run(cmd + list(options), capture_output=True, text=True, check=False)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report, = set(self.folder.glob("*.profile-*.json")) - reports
        with self.output.open(newline="") as handle:
            return list(csv.DictReader(handle)), json.loads(report.read_text())

    @unittest.skipUnless(find_spec("boto3") and find_spec("pyarrow"), "optional S3 input dependencies")
    def test_s3_incremental_parquet_export(self):
        from botocore.exceptions import ClientError

        client = Mock(spec=["get_paginator", "get_object"])
        prefix = "public_ds/ttpv1/"
        objects = {}

        def publish(label, revision):
            time = np.arange(241, dtype=float)
            frame = pd.DataFrame({"t": time, **{v: time + revision for v in exporter.BODY}})
            objects[prefix + label + "/" + RECEIVER + ".parquet"] = (frame.to_parquet(), f'"{revision}"')

        def pages(**kwargs):
            self.assertEqual(kwargs, {"Bucket": "benchmark-vv-data", "Prefix": prefix})
            yield {"Contents": [{"Key": prefix + "metrics.csv"}, {"Key": prefix + "A/surfdef.parquet"}]}
            for key, (raw, etag) in objects.items():
                yield {"Contents": [{"Key": key, "ETag": etag, "Size": len(raw)}]}

        def get_object(Bucket, Key, IfMatch):
            self.assertEqual(Bucket, "benchmark-vv-data")
            raw, etag = objects[Key]
            self.assertEqual(IfMatch, etag)
            return {"Body": io.BytesIO(raw), "ContentLength": len(raw)}

        client.get_paginator.return_value.paginate.side_effect = pages
        client.get_object.side_effect = get_object
        argv = [str(SCRIPT), "--benchmark", "ttpv1", "--s3", "--metric", "nrmse",
                "--output", str(self.output), "--eg-start", "0.01", "--lowpass", "0", "--dt", "1"]
        publish("A", 1)
        publish("B", 2)
        with patch.object(sys, "argv", argv), patch.object(exporter, "s3_client", return_value=client):
            self.assertEqual(exporter.main(), 0)
            self.assertEqual(client.get_object.call_count, 2)
            original = self.output.read_bytes()
            self.assertEqual(exporter.main(), 0)
            self.assertEqual(client.get_object.call_count, 2)
            self.assertEqual(self.output.read_bytes(), original)
            publish("C", 3)
            self.assertEqual(exporter.main(), 0)
            with self.output.open() as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 18)
            self.assertEqual({r["t_start_s"] for r in rows}, {"30.0"})
            self.assertAlmostEqual(float(rows[0]["value"]), 1 / 210)
            previous = self.output.read_bytes()
            publish("B", 4)
            client.get_object.side_effect = ClientError({"Error": {"Code": "PreconditionFailed"}}, "GetObject")
            self.assertEqual(exporter.main(), 1)
            self.assertEqual(self.output.read_bytes(), previous)
            client.get_object.side_effect = get_object
            self.assertEqual(exporter.main(), 0)
            with self.output.open() as handle:
                updated = list(csv.DictReader(handle))
            self.assertEqual(len(updated), 18)
            self.assertAlmostEqual(float(updated[0]["value"]), 3 / 210)
        client.get_paginator.assert_called_with("list_objects_v2")

    def test_unsafe_labels_and_receiver_size(self):
        for name in ("=label", "  +label", "＠label", "line\nbreak"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                exporter.check_identifier(name)
        exporter.check_identifier("SeisSol-v2.1")
        path, _ = self.submission("A")
        with patch.object(exporter, "MAX_RECEIVER_BYTES", 64):
            with self.assertRaisesRegex(ValueError, "limit"):
                exporter.read_receiver((path, f"A/{RECEIVER}.csv"), exporter.BODY, Counter())
            with self.assertRaisesRegex(ValueError, "limit"):
                exporter.read_limited(io.BytesIO(bytes(65)), "receiver")

    @unittest.skipUnless(find_spec("pyarrow"), "optional S3 input dependency")
    def test_parquet_checks_decoded_size_before_reading_values(self):
        import pyarrow as pa
        import pyarrow.parquet as pq

        sink = pa.BufferOutputStream()
        table = pa.table({"t": np.arange(1000), "z-vel": np.zeros(1000)})
        pq.write_table(table, sink)
        raw = sink.getvalue().to_pybytes()
        with patch.object(exporter, "MAX_RECEIVER_BYTES", len(raw)), self.assertRaisesRegex(ValueError, "limit"):
            exporter.parse_parquet(raw, "receiver", ["z-vel"])

    @unittest.skipUnless(find_spec("boto3"), "optional S3 input dependency")
    def test_s3_rejects_oversize_before_read_and_omits_provider_details(self):
        from botocore.exceptions import CredentialRetrievalError

        source = exporter.S3Receiver("bucket", f"public_ds/ttpv1/A/{RECEIVER}.parquet", "revision")
        with patch.object(exporter, "s3_client") as client:
            body = Mock()
            client.return_value.get_object.return_value = {"Body": body, "ContentLength": exporter.MAX_RECEIVER_BYTES + 1}
            with self.assertRaisesRegex(ValueError, "limit"):
                exporter.read_receiver(source, exporter.BODY, Counter())
            body.read.assert_not_called()
            body.close.assert_called_once()
            client.side_effect = CredentialRetrievalError(provider="test", error_msg="private diagnostic")
            with self.assertRaisesRegex(OSError, "CredentialRetrievalError") as caught:
                exporter.s3_inputs("bucket", "ttpv1")
            self.assertNotIn("private diagnostic", str(caught.exception))

    @unittest.skipUnless(find_spec("psutil"), "optional exporter profiling dependency")
    def test_short_end_skip_content_change_and_repeat(self):
        a, signal_a = self.submission("A")
        b, _ = self.submission("B", end=239)
        rows, report = self.export([a, b], "--metric", "nrmse")
        self.assertEqual(rows, [])
        self.assertEqual(report["tasks"][0]["skipped_pair_metrics"], 1)
        _, signal_b = self.submission("B", phase=1)
        rows, report = self.export([a, b], "--metric", "nrmse")
        self.assertEqual(report["cache_misses"], 1)
        self.assertEqual(len(rows), 6)
        left, right = signal_a[30:], signal_b[30:]
        expected = np.sqrt(np.mean((left - right) ** 2)) / max(np.ptp(left), np.ptp(right))
        self.assertAlmostEqual(float(rows[0]["value"]), expected)
        self.assertEqual(rows[0]["t_start_s"], "30.0")
        self.assertEqual(rows[0]["sample_count"], "211")
        repeated, report = self.export([a, b], "--metric", "nrmse")
        self.assertEqual(repeated, rows)
        self.assertEqual(report["task_count"], 0)

    @unittest.skipUnless(find_spec("obspy") and find_spec("psutil"), "optional offline EG dependencies")
    def test_incremental_envelopes_and_metric_specific_coverage(self):
        from obspy.signal.tf_misfit import eg

        a, left = self.submission("A")
        b, right = self.submission("B", phase=1)
        options = ("--envelope-cache-gib", "0.1")
        rows, _ = self.export([a, b], *options)
        value = next(float(row["value"]) for row in rows if row["metric"] == "eg" and row["variable"] == "x-disp")
        self.assertAlmostEqual(value, eg(left, right, dt=1, fmin=0.01, fmax=0.4, st2_isref=False))
        c, _ = self.submission("C", phase=2)
        rows, report = self.export([c], *options)
        self.assertEqual(len(rows), 36)
        stats, = report["tasks"]
        self.assertEqual(stats["wavelet_transforms"], 6)
        self.assertEqual(stats["envelope_cache_hits"], 12)
        late, _ = self.submission("late", start=1, phase=3)
        rows, report = self.export([late], *options)
        self.assertEqual(len(rows), 54)
        self.assertEqual(report["tasks"][0]["skipped_pair_metrics"], 3)
        self.assertEqual({row["metric"] for row in rows if "late" in (row["dataset_a"], row["dataset_b"])}, {"nrmse"})
