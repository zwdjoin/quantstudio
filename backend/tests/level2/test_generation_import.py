"""Level 2A synthetic generator and real Center publication integration."""
import hashlib
import gc
import gzip
import io
import json
import resource
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

from pfrt.cloud_validation_scale import (GENERATOR_VERSION, _file_sha256, _identity, _uncompressed_size,
    build_payload, read_scale_package, write_scale_package)
from pfrt.datasets.center import Center, Query
from pfrt.datasets.preview import preview_snapshot
from pfrt.datasets.store import digest


class CenterScaleImport(unittest.TestCase):
    def test_generator_is_fixed_seed_and_exact_size(self):
        first = build_payload(100, seed=71)
        repeat = build_payload(100, seed=71)
        other = build_payload(100, seed=72)
        self.assertEqual(first, repeat)
        self.assertNotEqual(first["market_bar"][0]["close"], other["market_bar"][0]["close"])
        self.assertEqual(len(first["market_bar"]), 100)
        self.assertTrue(all(row["source"] == "synthetic-m11" for row in first["market_bar"]))
        self.assertTrue(all(item["name"].startswith("Synthetic") for item in first["issuers"]))

    def test_center_import_100k_and_1m(self):
        observations = []
        for row_count in (100_000, 1_000_000):
            with self.subTest(rows=row_count), tempfile.TemporaryDirectory(prefix="qs-l2a-center-") as td:
                target = Path(td)
                generated = time.perf_counter()
                payload = build_payload(row_count, seed=320032)
                generation_finished = time.perf_counter()
                source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
                package_write_started = time.perf_counter()
                package_manifest = write_scale_package(payload, target / "package", 320032, source_commit)
                package_write_finished = time.perf_counter()
                package_bytes = package_manifest["files"][0]["bytes"]
                package_uncompressed_bytes = package_manifest["files"][0]["uncompressed_bytes"]
                del payload
                gc.collect()
                package_read_started = time.perf_counter()
                read_manifest, payload = read_scale_package(target / "package")
                package_read_finished = time.perf_counter()
                self.assertEqual(read_manifest, package_manifest)
                self.assertEqual(len(payload["market_bar"]), row_count)
                self.assertEqual(payload["source"], "synthetic-m11")
                self.assertEqual(payload["license"], "project-test-only")

                # Exercise the existing preflight preview on a bounded sample.
                # The public JSON preview endpoint has a 64 KiB request limit;
                # the full scale dataset is published through Center directly.
                preview_payload = dict(payload, market_bar=payload["market_bar"][:100])
                preview_raw = json.dumps(preview_payload, sort_keys=True, separators=(",", ":")).encode()
                preview_started = time.perf_counter()
                preview = preview_snapshot(preview_payload, preview_raw, "2025-01-01T00:00:00Z")
                self.assertTrue(preview["synthetic"])
                self.assertEqual(len(preview["rows"]), 100)
                preview_finished = time.perf_counter()

                center = Center(target / "center-store")
                request_id = f"l2a_{row_count}_seed320032"
                import_started = time.perf_counter()
                version = center.publish_request(payload, request_id)
                import_finished = time.perf_counter()
                center_manifest = center.verify(version, strict=True)
                file_entry = center_manifest["files"]["market_bar"]
                parquet = center.path(file_entry["path"])
                self.assertEqual(file_entry["rows"], row_count)
                self.assertEqual(digest(parquet), file_entry["sha256"])
                self.assertEqual(center_manifest["schema_version"], 2)
                self.assertEqual(center_manifest["quality_status"], "VALIDATED_SYNTHETIC")
                self.assertEqual(center.latest_version(), version)
                versions = center.list_versions()
                self.assertEqual([v["version"] for v in versions], [version])

                # Verify published rows using the application query contract.
                instrument = payload["instruments"][0]
                rows = center.fetch(Query(version=version, dataset="market_bar", as_of="2025-01-01T00:00:00Z", instruments=[instrument], start=payload["calendar"][0], end=payload["calendar"][-1], limit=1000))
                self.assertEqual(len(rows), min(1000, row_count))
                self.assertEqual(rows, sorted(rows, key=lambda row: (row["instrument_id"], row["period"], row["trade_date"], row["source"])))
                query_finished = time.perf_counter()
                observations.append({
                    "rows": row_count,
                    "generator_seconds": round(generation_finished - generated, 3),
                    "package_write_seconds": round(package_write_finished - package_write_started, 3),
                    "package_read_hash_seconds": round(package_read_finished - package_read_started, 3),
                    "preview_sample_seconds": round(preview_finished - preview_started, 3),
                    "center_publish_seconds": round(import_finished - import_started, 3),
                    "single_security_query_seconds": round(query_finished - import_finished, 3),
                    "parquet_bytes": parquet.stat().st_size,
                    "package_gzip_bytes": package_bytes,
                    "package_uncompressed_bytes": package_uncompressed_bytes,
                    "parquet_sha256": file_entry["sha256"],
                    "versions": len(versions),
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "generator_version": GENERATOR_VERSION,
                    "seed": 320032,
                    "package_id": package_manifest["package_id"],
                })
                del center, payload
        self.assertEqual([result["rows"] for result in observations], [100_000, 1_000_000])
        print("LEVEL2A_OBSERVATIONS=" + json.dumps(observations, sort_keys=True))

    def test_scale_package_hash_integrity(self):
        source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "package"
            payload = build_payload(20, seed=5)
            manifest = write_scale_package(payload, root, seed=5, source_commit=source_commit)
            restored_manifest, restored = read_scale_package(root)
            self.assertEqual(restored_manifest, manifest)
            self.assertEqual(restored, payload)
            self.assertEqual(manifest["files"][0]["rows"], 20)
            (root / manifest["files"][0]["path"]).write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "SCALE_FILE_HASH"):
                read_scale_package(root)

    def test_fake_row_is_rejected_even_after_manifest_hash_recomputed(self):
        source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "package"
            payload = build_payload(20, seed=5)
            payload["market_bar"][0]["instrument_id"] = "INS_REAL_600000"
            with self.assertRaisesRegex(ValueError, "SCALE_SYNTHETIC_REGENERATION_MISMATCH"):
                write_scale_package(payload, root, seed=5, source_commit=source_commit)

            payload = build_payload(20, seed=5)
            manifest = write_scale_package(payload, root, seed=5, source_commit=source_commit)
            data_path = root / manifest["files"][0]["path"]
            with gzip.open(data_path, "rt", encoding="utf-8") as stream:
                tampered = json.load(stream)
            tampered["market_bar"][0]["instrument_id"] = "INS_REAL_600000"
            with data_path.open("wb") as raw:
                with gzip.GzipFile(filename="", mode="wb", fileobj=raw, mtime=0) as zipped:
                    with io.TextIOWrapper(zipped, encoding="utf-8") as text:
                        json.dump(tampered, text, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
            manifest["files"][0].update(bytes=data_path.stat().st_size, sha256=_file_sha256(data_path), uncompressed_bytes=_uncompressed_size(data_path))
            manifest["package_id"] = _identity(manifest)
            (root / "manifest.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
            with self.assertRaisesRegex(ValueError, "SCALE_SYNTHETIC_REGENERATION_MISMATCH"):
                read_scale_package(root)

    def test_nested_manifest_is_rejected_as_unknown_file(self):
        source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td) / "package"
            write_scale_package(build_payload(20, seed=5), root, seed=5, source_commit=source_commit)
            nested = root / "nested" / "manifest.json"
            nested.parent.mkdir()
            nested.write_text("{}", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "SCALE_UNKNOWN_FILE"):
                read_scale_package(root)


if __name__ == "__main__":
    unittest.main()
