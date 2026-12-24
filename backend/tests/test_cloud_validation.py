import json
from pathlib import Path
import tempfile
import unittest

from pfrt.cloud_validation import build, validate


ROOT = Path(__file__).resolve().parents[2]


class CloudValidation(unittest.TestCase):
    def test_deterministic_level0_level1_package_and_read_only_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            one, two = base / "one", base / "two"
            build(ROOT, one)
            build(ROOT, two)
            self.assertEqual((one / "manifest.json").read_bytes(), (two / "manifest.json").read_bytes())
            before = {p.relative_to(one).as_posix(): p.read_bytes() for p in one.rglob("*") if p.is_file()}
            report = validate(one, base / "report.json")
            self.assertEqual(report["package_id"], json.loads((one / "manifest.json").read_text())["package_id"])
            self.assertTrue(all(item["status"] == "passed" for item in report["checks"]))
            self.assertEqual(before, {p.relative_to(one).as_posix(): p.read_bytes() for p in one.rglob("*") if p.is_file()})

    def test_unknown_file_and_hash_tampering_fail_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            build(ROOT, package)
            (package / "surprise.db").write_bytes(b"synthetic")
            with self.assertRaisesRegex(ValueError, "UNKNOWN_PACKAGE_FILE"):
                validate(package)
            (package / "surprise.db").unlink()
            (package / "fixtures/level1-cases.synthetic.json").write_text("{}")
            with self.assertRaisesRegex(ValueError, "MANIFEST_HASH_MISMATCH"):
                validate(package)

    def test_manifest_path_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            build(ROOT, package)
            manifest = json.loads((package / "manifest.json").read_text())
            manifest["files"][0]["path"] = "../escape"
            (package / "manifest.json").write_text(json.dumps(manifest))
            with self.assertRaisesRegex(ValueError, "UNSAFE_MANIFEST_PATH"):
                validate(package)

    def test_report_cannot_write_into_read_only_input_and_scanner_rejects_credentials(self):
        from pfrt.cloud_validation import _scan
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            build(ROOT, package)
            before = (package / "manifest.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "REPORT_MUST_BE_OUTSIDE_PACKAGE"):
                validate(package, package / "manifest.json")
            self.assertEqual(before, (package / "manifest.json").read_bytes())
            secret = Path(tmp) / "secret.json"
            for value in ('{"token":"dummy-secret-value"}', 'Bearer dummy-token-123456789', 'ghp_dummycredential1234567890'):
                secret.write_text(value)
                with self.assertRaisesRegex(ValueError, "CREDENTIAL_PATTERN"):
                    _scan(secret, "synthetic")
            for value in ("/root/private.db", "/tmp/quantstudio/data.sqlite", "/var/folders/user/market.db", "/Users/alice/data.day"):
                secret.write_text(value)
                with self.assertRaisesRegex(ValueError, "LOCAL_PATH_PATTERN"):
                    _scan(secret, "synthetic")

    def test_report_symlink_cannot_overwrite_package_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            build(ROOT, package)
            target = package / "fixtures/level1-cases.synthetic.json"
            before = target.read_bytes()
            report_link = Path(tmp) / "report.json"
            report_link.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "REPORT_SYMLINK"):
                validate(package, report_link)
            self.assertEqual(before, target.read_bytes())

    def test_rehashed_unrecognized_synthetic_records_are_rejected(self):
        import hashlib
        from pfrt.cloud_validation import _sha
        with tempfile.TemporaryDirectory() as tmp:
            package = Path(tmp) / "package"
            build(ROOT, package)
            cases_path = package / "fixtures/level1-cases.synthetic.json"
            cases = json.loads(cases_path.read_text())
            cases["cases"][0]["record"] = "600000;20240102;10.0;11.0;9.0;10.5"
            cases_path.write_text(json.dumps(cases, sort_keys=True, indent=2) + "\n")
            manifest_path = package / "manifest.json"
            manifest = json.loads(manifest_path.read_text())
            entry = next(x for x in manifest["files"] if x["path"] == "fixtures/level1-cases.synthetic.json")
            entry["bytes"], entry["sha256"] = cases_path.stat().st_size, _sha(cases_path)
            manifest["package_id"] = hashlib.sha256(json.dumps({"files": manifest["files"], "source_commit": manifest["source_commit"], "seed": manifest["generator"]["seed"]}, sort_keys=True).encode()).hexdigest()[:24]
            manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
            with self.assertRaisesRegex(ValueError, "SYNTHETIC_REGENERATION_MISMATCH"):
                validate(package)

    def test_rehashed_executable_contract_files_are_rejected_before_execution(self):
        import hashlib
        from pfrt.cloud_validation import _sha
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for relpath, mutation, message in (
                ("queries/smoke.sql", "-- malicious\nSELECT 1;\n", "UNTRUSTED_SMOKE_SQL"),
                ("schema/sqlite-schema.sql", "PRAGMA journal_mode=OFF;\n", "UNTRUSTED_SQLITE_DDL"),
                ("expected/smoke-results.json", None, "SMOKE_EXPECTATION_COUNT"),
            ):
                package = base / relpath.replace("/", "_")
                build(ROOT, package)
                target = package / relpath
                if mutation is None:
                    expected = json.loads(target.read_text())
                    expected["unknown_unit_pit_eligible"] = True
                    target.write_text(json.dumps(expected, sort_keys=True, indent=2) + "\n")
                else:
                    target.write_text(mutation)
                manifest_path = package / "manifest.json"
                manifest = json.loads(manifest_path.read_text())
                item = next(x for x in manifest["files"] if x["path"] == relpath)
                item["bytes"], item["sha256"] = target.stat().st_size, _sha(target)
                manifest["package_id"] = hashlib.sha256(json.dumps({"files": manifest["files"], "source_commit": manifest["source_commit"], "seed": manifest["generator"]["seed"]}, sort_keys=True).encode()).hexdigest()[:24]
                manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
                with self.assertRaisesRegex(ValueError, message):
                    validate(package)


if __name__ == "__main__":
    unittest.main()
