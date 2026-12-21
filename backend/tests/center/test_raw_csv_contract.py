import hashlib
import unittest

from pfrt.datasets.raw_csv_contract import CONTRACT_VERSION, FIELDS, preflight_csv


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


if __name__ == "__main__":
    unittest.main()
