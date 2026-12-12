"""Independently verify a trusted national services and household case export."""

import argparse
import csv
import json
from math import fsum, isfinite
from pathlib import Path

from . import households
from .households import MONTHS, TOL, equal
from .transition import check, require

# National opening accounts. Convert annual IQD trillions to monthly USD millions.
UNIT = 1e6 / 1300 / 12
BASE = 17.9 * UNIT
PEOPLE = 46_118_793
CEILING = 1000 / 12
OPENING = {
    "debt_m": 129_500,
    "contingency_m": 4000,
    "arrears_m": 0,
    "service_arrears_m": 0,
    "bank_cash_m": 18_000,
}


def rule_from(info):
    require(
        isinstance(info, dict) and isinstance(info.get("service_rule"), dict), "missing service_rule"
    )
    rule = info["service_rule"]
    for name, limit in (("cap", 0.4), ("cover", 1), ("jobs_m", 75)):
        value = rule.get(name)
        require(type(value) in (float, int) and 0 <= value <= limit, f"invalid {name}")
    require(type(rule.get("brake")) is bool, "invalid brake")
    return rule


def brake(rule, oil, december):
    return rule["brake"] and (oil < 8250 - 1e-6 or december > 1e-6)


def orders(rule, population, rail, oil, december, delayed):
    """Decide before tender. An arrears trigger stays fixed throughout the following year."""
    ordinary = 28.8 * UNIT - CEILING - rail
    require(ordinary >= 0 and population > 0, "invalid service base")
    target = BASE * population / PEOPLE
    maximum = ordinary * rule["cap"]
    extra = min(maximum, max(0, target - BASE) * rule["cover"])
    cancelled = maximum if brake(rule, oil, december) else extra
    pending = ordinary - cancelled - delayed
    gap = max(0, -pending)
    return {
        "ordinary_base_m": ordinary,
        "service_target_m": target,
        "service_order_m": extra,
        "cancelled_m": cancelled,
        "service_gap_m": gap,
        "service_paid_m": BASE + extra - gap,
    }


def finance(row, previous, plan):
    """Apply the sovereign loan ceiling, available bank funds and then the contingency balance."""
    debt, old = previous["debt_m"], previous["arrears_m"]
    opening = previous["bank_cash_m"]
    interest = debt * 2.5 * UNIT / OPENING["debt_m"]
    principal = debt * 0.06 / 12
    due = (155.4 - 2.5) * UNIT + interest + plan["service_order_m"] - plan["cancelled_m"]
    deficit = due - row["revenue_m"]
    room = (
        opening
        + row["bank_funding_m"]
        + row["repaid_credit_m"]
        - row["bank_loss_m"]
        - row["new_credit_m"]
    )
    require(room >= -TOL, "project lending exceeds bank capacity")
    net = min(23_500 / 12, max(0, room), max(principal - debt, deficit + old))
    remaining = max(0, old + deficit - net)
    draw = min(previous["contingency_m"], remaining)
    arrears = remaining - draw
    return {
        "bank_open_m": opening,
        "bank_cash_m": max(0, room - net),
        "obligations_m": due,
        "financing_m": deficit,
        "principal_m": principal,
        "interest_m": interest,
        "gross_borrowing_m": principal + net,
        "debt_m": debt + net,
        "contingency_m": previous["contingency_m"] - draw,
        "arrears_m": arrears,
        "delayed_m": max(0, arrears - old),
        "arrears_paid_m": max(0, old - arrears),
    }


def service_delivery(plan, funded, previous, share):
    """Pay old service bills before old capital bills. Only fresh work can add current jobs."""
    extra = max(0, plan["service_order_m"] - plan["service_gap_m"])
    cleared = min(previous["service_arrears_m"], funded["arrears_paid_m"])
    outstanding = previous["service_arrears_m"] + plan["service_gap_m"] - cleared
    require(outstanding <= funded["arrears_m"] + TOL, "service arrears exceed total arrears")
    return {
        "extra_paid_m": extra,
        "old_services_settled_m": cleared,
        "service_arrears_m": outstanding,
        "service_fx_change_m": extra * share - plan["cancelled_m"] * 0.45,
    }


def check_payments(row, payments, annual, previous, label):
    ledger = {p["item"]: p for p in payments}
    require(len(ledger) == len(payments), f"{label} duplicate posting")

    def amount(item, source="central", recipient="firms"):
        p = ledger[item]
        require(
            (p["payer"], p["recipient"]) == (source, recipient), f"{label} wrong parties for {item}"
        )
        return p["usd_m"]

    def match(actual, expected, name):
        equal(actual, expected, f"{label} {name}")

    rail = amount("rail capital")
    city = amount("Baghdad service")
    match(rail, annual["rail"] / 12, "rail")
    match(rail + city, annual["city"] / 12, "integrated Baghdad payment")
    left = row["ordinary_base_m"] - row["cancelled_m"] - row["delayed_m"]
    match(amount("other existing capital"), max(0, left), "ordinary capital")
    match(amount("maintenance"), row["maintenance_m"], "maintenance")
    transfers = 0
    for region in ("KRI", "governorates"):
        transfer = amount(region + " transfer", "central", region)
        local = row["kri_own_m"] if region == "KRI" else 0
        match(amount(region + " essential services", region), transfer + local, region)
        transfers += transfer
    match(amount("KRI own income", "firms", "KRI"), row["kri_own_m"], "KRI own income")
    match(transfers, row["services_m"], "regional transfers")
    match(city + transfers + row["maintenance_m"], row["service_paid_m"], "services paid")
    for item in ("training", "overlap", "protection", "capital", "legacy"):
        match(
            amount(item, "central", "households" if item == "protection" else "firms"),
            row[item + "_m"],
            item,
        )
    held = amount("contract hold", "central", "supplier escrow")
    paid = amount("paid service contracts")
    match(paid + held, row["contract_m"], "contract appropriation")
    match(held, row["contract_held_m"], "contract hold")
    match(
        paid + amount("delayed settlement", "supplier escrow"), row["contract_paid_m"], "contracts paid"
    )
    for item, base in (("salary", 60.8), ("pensions", 17.8)):
        match(amount(item, "central", "households"), base * UNIT, item)
        match(row[item + "_m"], base * UNIT, item)
    match(row["transfers_m"], 27.5 * UNIT, "public transfers")
    for item in ("principal", "interest"):
        match(amount(item, "central", "banks"), row[item + "_m"], item)
    match(amount("refinancing and draw", "banks", "central"), row["gross_borrowing_m"], "borrowing")
    match(
        amount("contingency draw", "contingency", "central"),
        previous["contingency_m"] - row["contingency_m"],
        "draw",
    )
    match(amount("prior arrears"), row["arrears_paid_m"], "arrears")
    match(amount("oil receipts", "firms", "central"), row["oil_m"], "oil")
    income = fsum(
        amount(k, "firms", "central") for k in ("oil receipts", "tax", "non-tax", "revenue rounding")
    )
    match(income, row["revenue_m"], "revenue")
    for item, source, to, field in (
        ("term funding", "depositors", "banks", "bank_funding_m"),
        ("loss provision", "banks", "loss reserve", "bank_loss_m"),
        ("new credit", "banks", "firms", "new_credit_m"),
        ("credit repayment", "firms", "banks", "repaid_credit_m"),
    ):
        match(amount(item, source, to), row[field], item)
    cash = fsum(p["usd_m"] for p in payments if p["payer"] == "central")
    match(
        cash,
        row["obligations_m"] + row["principal_m"] - row["delayed_m"] + row["arrears_paid_m"],
        "central payments",
    )
    match(cash, fsum(p["usd_m"] for p in payments if p["recipient"] == "central"), "central cash")


def records(path, index):
    result = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        require(len(set(fields)) == len(fields), f"{path} duplicate header")
        for raw in reader:
            key = tuple(int(raw[field]) for field in index)
            require(key not in result, f"{path} duplicate {key}")
            row = {k: float(v) for k, v in raw.items() if k not in ("package", "scenario")}
            require(all(isfinite(v) for v in row.values()), f"{path} non-finite value at {key}")
            result[key] = row
    return result


def verify(directory):
    info = json.loads((directory / "case.json").read_bytes())
    rule = rule_from(info)
    share = info["service_import_share"]
    require(type(share) in (int, float) and 0 <= share <= 1, "invalid service import share")
    accounts = households.verify(directory)
    require(info["population"] in ("model", "medium"), "invalid population path")
    limit = 0 if info["package"] == "Continuation" else 130
    equal(info["annual_programme_limit_m"], limit, "annual programme limit")
    annual = records(directory / "annual.csv", ("year",))
    monthly = records(directory / "monthly.csv", ("year", "month"))
    postings = households.read(
        directory / "transactions.csv", ("usd_m",), ("payer", "recipient", "item")
    )
    wallets = households.read(directory / "wallets.csv", ("people",))
    require(set(annual) == {(year,) for year, _ in MONTHS}, "invalid annual horizon")
    require(set(monthly) == set(MONTHS), "invalid monthly horizon")
    previous = OPENING
    for (year,) in sorted(annual):
        summary = annual[year,]
        december = previous["arrears_m"]
        oil = 8250 * (info["settings"]["oil"] if 2030 <= year <= 2034 else 1)
        rows = [monthly[year, i] for i in range(1, 13)]
        for month, row in enumerate(rows, 1):
            label = f"{year}-{month:02d}"
            check(row)
            equal(row["ceiling_m"], CEILING, f"{label} programme ceiling")
            equal(row["oil_m"], oil, f"{label} annual oil setting")
            population = fsum(w["people"] for w in wallets[year, month])
            equal(summary["population"], population, f"{label} population")
            plan = orders(
                rule, population, summary["rail"] / 12, row["oil_m"], december, row["delayed_m"]
            )
            funded = finance(row, previous, plan)
            delivery = service_delivery(plan, funded, previous, share)
            for field, expected in (plan | funded | delivery).items():
                equal(row[field], expected, f"{label} {field}")
            check_payments(row, postings[year, month], summary, previous, label)
            previous = row
        for field in ("debt", "arrears", "bank_cash"):
            equal(summary[field], previous[field + "_m"], f"{year} closing {field}")
        for field in (
            "service_gap",
            "financing",
            "revenue",
            "household_gap",
            "ceiling",
            "protection",
            "contract",
            "overlap",
            "training",
            "legacy",
        ):
            equal(summary[field], fsum(r[field + "_m"] for r in rows), f"{year} {field}")
        equal(summary["committed"], fsum(r["capital_m"] for r in rows), f"{year} committed capital")
        programme = fsum(summary[k] for k in ("committed", "overlap", "training", "protection"))
        require(programme <= limit + TOL, f"{year} programme above its cap")
        equal(summary["existing"], fsum(r["obligations_m"] for r in rows), f"{year} obligations")
        for field in ("service_order_m", "service_target_m", "service_paid_m", "cancelled_m"):
            equal(summary[field], fsum(r[field] for r in rows), f"{year} {field}")
        equal(summary["finance_brake"], int(brake(rule, rows[0]["oil_m"], december)), f"{year} brake")
        extra = fsum(r["extra_paid_m"] for r in rows)
        equal(summary["funded_extra_m"], extra, f"{year} funded orders")
        equal(
            summary["service_jobs"],
            extra * rule["jobs_m"] * summary["essential"],
            f"{year} service jobs",
        )
        equal(summary["lost_build_jobs"], summary["cancelled_m"] * 21, f"{year} lost build jobs")
        if info["population"] == "medium" and year == 2050:
            equal(summary["population"], 73_770_000, "medium population anchor")
    return accounts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="directory exported by services.case")
    args = parser.parse_args()
    try:
        count = verify(args.directory)
    except (KeyError, TypeError, OSError, ValueError, csv.Error) as exc:
        parser.exit(1, f"Service check failed: {exc}\n")
    print(f"Verified {len(MONTHS)} months of public services and {count} household accounts")


if __name__ == "__main__":
    main()
