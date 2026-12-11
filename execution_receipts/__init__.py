"""Validate replay and recovery receipts against the shared v1 contract."""

import argparse
import json
from pathlib import Path

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError


SCHEMA = json.loads(Path(__file__).with_name("execution-receipt-v1.schema.json").read_bytes())
VALIDATOR = Draft202012Validator(SCHEMA)


def read_receipt(path):
    receipt = json.loads(path.read_bytes())
    VALIDATOR.validate(receipt)
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path, nargs="+")
    args = parser.parse_args()
    Draft202012Validator.check_schema(SCHEMA)
    for path in args.receipts:
        try:
            read_receipt(path)
        except (ValueError, OSError, ValidationError) as exc:
            parser.exit(1, f"{path}: {exc}\n")
        print(f"{path}: {SCHEMA['$id']}")
