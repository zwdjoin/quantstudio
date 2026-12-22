"""Level 2A synthetic generator and real Center publication integration."""
import hashlib
import json
import resource
import tempfile
import time
import unittest
from pathlib import Path

from pfrt.cloud_validation_scale import GENERATOR_VERSION, build_payload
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
                self.assertEqual(len(payload["market_bar"]), row_count)
                self.assertEqual(payload["source"], "synthetic-m11")
                self.assertEqual(payload["license"], "project-test-only")

                # Exercise the existing preflight preview on a bounded sample.
                # The public JSON preview endpoint has a 64 KiB request limit;
                # the full scale dataset is published through Center directly.
                preview_payload = dict(payload, market_bar=payload["market_bar"][:100])
                preview_raw = json.dumps(preview_payload, sort_keys=True, separators=(",", ":")).encode()
                preview = preview_snapshot(preview_payload, preview_raw, "2025-01-01T00:00:00Z")
                self.assertTrue(preview["synthetic"])
                self.assertEqual(len(preview["rows"]), 100)
                preview_finished = time.perf_counter()

                center = Center(target / "center-store")
                request_id = f"l2a_{row_count}_seed320032"
                import_started = time.perf_counter()
                version = center.publish_request(payload, request_id)
                import_finished = time.perf_counter()
                manifest = center.verify(version, strict=True)
                file_entry = manifest["files"]["market_bar"]
                parquet = center.path(file_entry["path"])
                self.assertEqual(file_entry["rows"], row_count)
                self.assertEqual(digest(parquet), file_entry["sha256"])
                self.assertEqual(manifest["schema_version"], 2)
                self.assertEqual(manifest["quality_status"], "VALIDATED_SYNTHETIC")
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
                    "preview_sample_seconds": round(preview_finished - generation_finished, 3),
                    "center_publish_seconds": round(import_finished - import_started, 3),
                    "single_security_query_seconds": round(query_finished - import_finished, 3),
                    "parquet_bytes": parquet.stat().st_size,
                    "parquet_sha256": file_entry["sha256"],
                    "versions": len(versions),
                    "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    "generator_version": GENERATOR_VERSION,
                    "seed": 320032,
                    "package_id": hashlib.sha256(f"{GENERATOR_VERSION}:{row_count}:320032".encode()).hexdigest()[:24],
                })
                del center, payload
        self.assertEqual([result["rows"] for result in observations], [100_000, 1_000_000])
        print("LEVEL2A_OBSERVATIONS=" + json.dumps(observations, sort_keys=True))


if __name__ == "__main__":
    unittest.main()
