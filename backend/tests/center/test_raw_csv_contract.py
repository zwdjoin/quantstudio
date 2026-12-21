import hashlib
import os
import stat
import tempfile
import unittest

from pfrt.datasets.raw_csv_contract import CONTRACT_VERSION, FIELDS, preflight_csv, stage_authorized_csv


class RawCsvContractTests(unittest.TestCase):
    def setUp(self):
        self.raw = ("ticker,date,O,H,L,C,qty,value\n"
                    "sh600000,2024-01-02,10.1,11,9,10.5,100,1050\n").encode()
        self.declaration = {
            "contract_version": CONTRACT_VERSION,
            "source_id": "user-file-1",
            "license_id": "local-authorized",
            "encoding": "utf-8-sig",
            "field_mapping": dict(zip(FIELDS, ("ticker", "date", "O", "H", "L", "C", "qty", "value"))),
            "units": {"open": "unknown", "high": "unknown", "low": "unknown", "close": "unknown",
                      "volume": "unknown", "turnover": "unknown"},
            "input_sha256": hashlib.sha256(self.raw).hexdigest(),
            "authorized": True,
        }

    def test_valid_file_is_preflight_only_and_units_remain_unknown(self):
        result = preflight_csv(self.raw, self.declaration)
        self.assertEqual(result.row_count, 1)
        self.assertEqual(result.quality_status, "UNIT_UNVERIFIED")
        self.assertFalse(result.publishable)

    def test_authorization_digest_mapping_and_unit_are_required(self):
        for field, value in (("authorized", False), ("input_sha256", "0" * 64)):
            bad = dict(self.declaration, **{field: value})
            with self.assertRaises(ValueError):
                preflight_csv(self.raw, bad)
        bad = dict(self.declaration, units={**self.declaration["units"], "volume": "contracts"})
        with self.assertRaises(ValueError):
            preflight_csv(self.raw, bad)

    def test_quality_errors_reject_entire_file(self):
        for changed in (self.raw.replace(b"2024-01-02", b"2024-99-99"),
                        self.raw.replace(b",10.1,11,9,10.5,", b",10.1,8,9,10.5,"),
                        self.raw.replace(b",100,1050", b",NaN,1050")):
            declaration = dict(self.declaration, input_sha256=hashlib.sha256(changed).hexdigest())
            with self.assertRaises(ValueError):
                preflight_csv(changed, declaration)

    def test_stage_atomic_deduplicated_private_and_metadata_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "staging")
            first = stage_authorized_csv(self.raw, self.declaration, root)
            second = stage_authorized_csv(self.raw, self.declaration, root)
            self.assertTrue(first["created"])
            self.assertFalse(second["created"])
            self.assertEqual(open(first["path"], "rb").read(), self.raw)
            self.assertEqual(stat.S_IMODE(os.stat(first["path"]).st_mode), 0o600)
            self.assertFalse(first["metadata"]["publishable"])
            names = set(os.listdir(root))
            self.assertFalse(any(name.endswith(".tmp") for name in names))

    def test_stage_rejects_unauthorized_oversize_hash_corruption_and_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "staging")
            bad = dict(self.declaration, authorized=False)
            with self.assertRaisesRegex(ValueError, "CSV_AUTHORIZATION_REQUIRED"):
                stage_authorized_csv(self.raw, bad, root)
            with self.assertRaisesRegex(ValueError, "CSV_SIZE"):
                stage_authorized_csv(self.raw + b" " * (8 * 1024 * 1024), self.declaration, root)
            info = stage_authorized_csv(self.raw, self.declaration, root)
            with open(info["path"], "wb") as stream:
                stream.write(b"tampered")
            with self.assertRaisesRegex(ValueError, "CSV_STAGING_CORRUPT"):
                stage_authorized_csv(self.raw, self.declaration, root)
        with tempfile.TemporaryDirectory() as tmp:
            actual = os.path.join(tmp, "actual")
            os.mkdir(actual)
            link = os.path.join(tmp, "link")
            os.symlink(actual, link)
            with self.assertRaisesRegex(ValueError, "CSV_STAGING_ROOT"):
                stage_authorized_csv(self.raw, self.declaration, link)

    def test_same_content_with_different_source_license_or_units_conflicts(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "staging")
            stage_authorized_csv(self.raw, self.declaration, root)
            for changes in (
                    {"source_id": "different-source"},
                    {"license_id": "different-license"},
                    {"units": {**self.declaration["units"], "volume": "lots"}}):
                changed = {**self.declaration, **changes}
                with self.assertRaisesRegex(ValueError, "CSV_STAGING_DECLARATION_CONFLICT"):
                    stage_authorized_csv(self.raw, changed, root)

    def test_retry_repairs_data_only_crash_window_and_missing_data_metadata_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "staging")
            os.mkdir(root, 0o700)
            digest = self.declaration["input_sha256"]
            data_path = os.path.join(root, digest + ".csv")
            with open(data_path, "xb") as stream:
                stream.write(self.raw)  # simulate death after data link, before metadata link
            repaired = stage_authorized_csv(self.raw, self.declaration, root)
            self.assertTrue(repaired["created"])
            self.assertTrue(os.path.isfile(os.path.join(root, digest + ".json")))

        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "staging")
            os.mkdir(root, 0o700)
            digest = self.declaration["input_sha256"]
            with open(os.path.join(root, digest + ".json"), "x", encoding="utf-8") as stream:
                stream.write('{"input_sha256":"' + digest + '"}')
            with self.assertRaisesRegex(ValueError, "CSV_STAGING_DATA_MISSING"):
                stage_authorized_csv(self.raw, self.declaration, root)


if __name__ == "__main__":
    unittest.main()
