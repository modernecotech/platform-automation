"""Reconcile one trusted Iraqi household case exported by Cylinder Seal."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from itertools import product
from math import fsum, isclose, isfinite
from pathlib import Path

from .transition import require

MONTHS = tuple(product(range(2027, 2052), range(1, 13)))
GROUPS = ("Lower income", "Other households", "Higher income")
AREAS = (
    "Duhok",
    "Nineveh",
    "Sulaymaniyah",
    "Kirkuk",
    "Erbil",
    "Diyala",
    "Anbar",
    "Baghdad",
    "Babil",
    "Karbala",
    "Wasit",
    "Salah al-Din",
    "Najaf",
    "Qadisiyah",
    "Muthanna",
    "Dhi Qar",
    "Maysan",
    "Basra",
)
WALLET = (
    "people",
    "opening_m",
    "receipts_m",
    "redirect_m",
    "income_m",
    "target_m",
    "draw_m",
    "deposit_m",
    "spent_m",
    "gap_m",
    "closing_m",
)
TOTALS = {
    "savings_draw_m": "draw_m",
    "savings_deposit_m": "deposit_m",
    "savings_m": "closing_m",
    "actual_purchases_m": "spent_m",
    "household_gap_m": "gap_m",
}
POSTINGS = {
    **{
        item: ("central", "households", "receipts_m")
        for item in ("salary", "pensions", "transfers", "protection")
    },
    **{
        item: ("firms", "households", "receipts_m")
        for item in ("private earnings", "employee distribution", "citizen distribution")
    },
    "transfers outside household coverage": ("central", "unclassified recipients", "outside_m"),
    "prior household savings": ("household reserves", "households", "draw_m"),
    "household savings deposit": ("households", "household reserves", "deposit_m"),
    "household purchases": ("households", "firms", "spent_m"),
}
TOL = 1e-7  # USD 0.10 in USD millions


def equal(actual, expected, label):
    require(
        isclose(actual, expected, rel_tol=0, abs_tol=TOL), f"{label} got {actual}, expected {expected}"
    )


def read(path, numbers, labels=()):
    periods = defaultdict(list)
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = csv.DictReader(stream)
        header = rows.fieldnames or []
        require(len(set(header)) == len(header), f"{path} duplicate column")
        require({"year", "month", *numbers, *labels} <= set(header), f"{path} missing column")
        for row in rows:
            require(
                None not in row and None not in row.values(), f"{path} malformed line {rows.line_num}"
            )
            for key in numbers:
                value = float(row[key])
                require(
                    isfinite(value) and (key == "redirect_m" or value >= -TOL),
                    f"{path} invalid {key} on line {rows.line_num}",
                )
                row[key] = value
            periods[int(row["year"]), int(row["month"])].append(row)
    require(periods.keys() == set(MONTHS), f"{path} missing or extra month")
    return periods


def check_wallet(row, label):
    require(row["people"] > 0, f"{label} empty group")
    income, spent = row["income_m"], row["spent_m"]
    available = row["opening_m"] + income
    equal(income, row["receipts_m"] + row["redirect_m"], f"{label} income")
    equal(spent, min(available, row["target_m"]), f"{label} spending")
    equal(row["gap_m"], row["target_m"] - spent, f"{label} gap")
    equal(row["draw_m"], max(0, spent - income), f"{label} draw")
    equal(row["deposit_m"], max(0, income - spent), f"{label} deposit")
    equal(spent + row["closing_m"], available, f"{label} cash")


def check_rule(info, rows, posted, label):
    """Replay the specified transfer split from the public cash actually reaching households."""
    if "household_transfer_share" in info:
        share = info["household_transfer_share"]
        require(type(share) in (float, int) and 0 <= share <= 1, "invalid household share")
        equal(
            posted["transfers"],
            share * (posted["transfers"] + posted["outside_m"]),
            f"{label} transfer share",
        )
    if "wallet_rule" not in info:
        return
    rule = info["wallet_rule"]
    require(isinstance(rule, list) and len(rule) == 3, "invalid wallet_rule")
    scope, fraction, guard = rule
    require(scope == ("national" if len(rows) == 3 else "area"), f"{label} wrong geography")
    require(
        type(fraction) in (float, int) and 0 <= fraction <= 1 and type(guard) is bool, "invalid shift"
    )
    by_area = defaultdict(dict)
    for row in rows:
        by_area[row["area"]][row["group"]] = row
    population = fsum(r["people"] for r in rows)
    for area, groups in by_area.items():
        low, middle, high = (groups[name] for name in GROUPS)
        move = fraction * posted["transfers"] * fsum(r["people"] for r in groups.values()) / population
        if guard:
            surplus = max(0, high["receipts_m"] - high["target_m"])
            need = max(0, low["target_m"] - low["receipts_m"] - low["opening_m"])
            move = min(move, surplus, need)
        for row, expected in ((low, move), (middle, 0), (high, -move)):
            equal(row["redirect_m"], expected, f"{label} {area} transfer rule")


def check_payments(rows, totals, label):
    """Transfers redirect existing receipts. Reserve draws are assets, outside income."""
    posted = Counter()
    seen = set()
    for row in rows:
        payer, to, item = row["payer"], row["recipient"], row["item"]
        if item not in POSTINGS:
            require(
                not {"households", "household reserves"} & {payer, to},
                f"{label} unknown posting {item}",
            )
            continue
        require(item not in seen, f"{label} duplicate posting {item}")
        seen.add(item)
        source, recipient, key = POSTINGS[item]
        require((payer, to) == (source, recipient), f"{label} wrong parties for {item}")
        if item == "transfers":
            posted["transfers"] = row["usd_m"]
        posted[key] += row["usd_m"]
    for key in ("receipts_m", "draw_m", "deposit_m", "spent_m"):
        equal(posted[key], totals[key], f"{label} postings {key}")
    require(totals["redirected"] <= posted["transfers"] + TOL, f"{label} redirects exceed transfers")
    return posted


def verify(directory):
    wallets = read(directory / "wallets.csv", WALLET, ("area", "group"))
    monthly = read(directory / "monthly.csv", TOTALS)
    payments = read(directory / "transactions.csv", ("usd_m",), ("item", "payer", "recipient"))
    config = directory / "case.json"
    info = json.loads(config.read_bytes()) if config.exists() else {}
    require(isinstance(info, dict), "invalid case.json")
    first = wallets[MONTHS[0]]
    areas = ("Iraq",) if len(first) == 3 else AREAS
    accounts = set(product(areas, GROUPS))
    equal(fsum(r["opening_m"] for r in first), 3200, "initial household savings")
    previous = {}
    for period in MONTHS:
        rows = wallets[period]
        label = f"{period[0]}-{period[1]:02d}"
        require(len(monthly[period]) == 1, f"{label} duplicate monthly account")
        keys = {(r["area"], r["group"]) for r in rows}
        require(len(rows) == len(keys) and keys == accounts, f"{label} missing or duplicate wallet")
        redirects = Counter()
        for row in rows:
            key = row["area"], row["group"]
            name = f"{label} {key[0]} {key[1]}"
            if key in previous:
                equal(row["opening_m"], previous[key], f"{name} opening")
            check_wallet(row, name)
            previous[key] = row["closing_m"]
            redirects[key[0]] += row["redirect_m"]
        for area, amount in redirects.items():
            equal(amount, 0, f"{label} {area} net redirection")
        totals = {key: fsum(r[key] for r in rows) for key in (*TOTALS.values(), "receipts_m")}
        totals["redirected"] = fsum(max(0, r["redirect_m"]) for r in rows)
        for field, key in TOTALS.items():
            equal(monthly[period][0][field], totals[key], f"{label} {field}")
        posted = check_payments(payments[period], totals, label)
        check_rule(info, rows, posted, label)
        # Reconcile additional controls when published with the core monthly records.
        controls = {
            "cash_target_m": totals["spent_m"] + totals["gap_m"],
            "unmet_survey_m": totals["draw_m"] + totals["gap_m"],
            "redirected_m": totals["redirected"],
            "transfers_m": posted["transfers"] + posted["outside_m"],
            "household_cash_change_m": 0,
        }
        for field, value in controls.items():
            if field in monthly[period][0]:
                equal(float(monthly[period][0][field]), value, f"{label} {field}")
    return len(accounts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "directory", type=Path, help="directory with wallets, monthly and transactions CSVs"
    )
    args = parser.parse_args()
    try:
        count = verify(args.directory)
    except (ValueError, OSError, csv.Error) as exc:
        parser.exit(1, f"Household check failed: {exc}\n")
    print(f"Verified {count} household accounts across {len(MONTHS)} months")


if __name__ == "__main__":
    main()
