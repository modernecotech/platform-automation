from pathlib import Path
import unittest

from jsonschema.exceptions import ValidationError

from execution_receipts import VALIDATOR, read_receipt


class ContractTests(unittest.TestCase):
    def test_both_receipt_types_and_incomplete_variants(self):
        for fixture, required in (("replay.json", "toolchain"), ("recovery.json", "osdc_revision")):
            with self.subTest(fixture=fixture):
                receipt = read_receipt(Path(__file__).with_name(fixture))
                incomplete = receipt.copy()
                del incomplete[required]
                with self.assertRaises(ValidationError):
                    VALIDATOR.validate(incomplete)
                with self.assertRaises(ValidationError):
                    VALIDATOR.validate({**receipt, "schema": "unknown.v2"})
                with self.assertRaises(ValidationError):
                    VALIDATOR.validate({**receipt, "ecocollect_revision": "main"})
