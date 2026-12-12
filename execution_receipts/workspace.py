"""Check the five trusted Iraq study checkouts, then reconcile a fresh case offline."""

import argparse
import csv
import json
import re
import subprocess
import sys
from collections import defaultdict
from math import fsum, isclose, isfinite
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from . import transition
from .transition import check, check_operator, require

OWNERS = ("EcoCollect", "OpenSourceDataCentre", "OpenSourceRail", "platform-automation")
FIRST, SECOND = "Storage", "Trade and reuse"
CASE = f"{FIRST} + {SECOND}"
CAP_M = 130
CELL = 530


def readers(root):
    """Check inline national entry points against local files, without network access."""
    study = (root / "cylinder_seal/national").resolve()
    require((study / "README.md").is_file(), "missing cylinder_seal/national/README.md")
    for repo in (*OWNERS, "cylinder_seal"):
        path = root / repo / "README.md"
        linked = False
        for href in re.findall(r"\]\(\s*<?([^\s>)]+)", path.read_text(encoding="utf-8")):
            url = urlsplit(href)
            target = unquote(url.path)
            if url.netloc == "github.com":
                target = re.sub(r"^/modernecotech/cylinder_seal/(?:tree|blob)/main/", "", target)
            elif repo == "cylinder_seal" and not url.netloc:
                target = target.removeprefix("./")
            else:
                continue
            if target.split("/")[0] != "national":
                continue
            local = (study.parent / target).resolve()
            require(
                local.is_relative_to(study) and local.exists(), f"{path} broken national link {href}"
            )
            if (local.is_file() and local.name == "README.md") or (local / "README.md").is_file():
                linked = True
        require(linked, f"{path} needs an inline link to a Cylinder Seal national study README")


def pins(study):
    """Delegate committed file and transformed export checks to the snapshot owner."""
    inputs = study / "inputs"
    manifest = json.loads((inputs / "snapshots.json").read_bytes())
    require(set(OWNERS) <= manifest["revisions"].keys(), "missing companion pin")
    require(
        Path(transition.__file__).read_bytes() == (inputs / "transition.py").read_bytes(),
        "running checks differ from the transition contract used in the study",
    )
    subprocess.run([sys.executable, "-B", "sync_inputs.py"], cwd=study, check=True)
    return len(manifest["snapshots"])


def records(path, labels=()):
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            if "package" in row:
                require(row["package"] == CASE, f"{path} unexpected portfolio")
            parsed = {}
            for key, value in row.items():
                if key in ("scenario", "package", *labels):
                    parsed[key] = value
                elif key in ("year", "month"):
                    parsed[key] = int(value)
                else:
                    parsed[key] = float(value)
                    require(isfinite(parsed[key]), f"{path} invalid {key}")
            yield parsed


def equal(actual, expected, label):
    require(
        isclose(actual, expected, abs_tol=1e-7, rel_tol=0), f"{label} got {actual}, expected {expected}"
    )


def reconcile_month(row, postings, city):
    """Match actual payment lines to the city account and the central cash outflow."""
    check(row)
    period = f"{row['year']}-{row['month']:02d}"
    ledger = {r["item"]: r for r in postings}
    require(len(ledger) == len(postings), f"{period} duplicate posting")
    rail = city["rail_capital_usd"] / 12e6
    for item, amount in (
        ("rail capital", rail),
        ("Baghdad service", city["integrated_public_cash_usd"] / 12e6 - rail),
        ("paid service contracts", row["contract_paid_m"] - ledger["delayed settlement"]["usd_m"]),
    ):
        payment = ledger[item]
        require(
            (payment["payer"], payment["recipient"]) == ("central", "firms"), f"{period} {item} parties"
        )
        equal(payment["usd_m"], amount, f"{period} {item}")
    # A second city payment under a different name also increases the central cash outflow.
    cash = fsum(r["usd_m"] for r in postings if r["payer"] == "central")
    expected = row["obligations_m"] + row["principal_m"] - row["delayed_m"] + row["arrears_paid_m"]
    equal(cash, expected, f"{period} central payments")
    equal(row["rail_gwh"], city["rail_annual_grid_gwh"] / 12, f"{period} rail electricity")
    equal(row["host_gwh"], city["city_records_host_kwh"] / 12e6, f"{period} city host electricity")


def reconcile_year(row, months, firms, workload, prior):
    """Separate city hosting, subscription electricity and the power used by crews."""
    year = row["year"]
    ai_gwh = row["ai_users"] * workload["it_kwh_per_user_year"] * workload["pue"] / 1e6
    require(0 <= ai_gwh <= workload["max_facility_gwh_year"] + 1e-7, f"{year} AI capacity")
    equal(fsum(m["ai_gwh"] for m in months), ai_gwh, f"{year} metered AI electricity")
    equal(row["ai_power"], ai_gwh, f"{year} annual AI electricity")
    require(len({f["id"] for f in firms}) == len(firms), f"{year} repeated operator")
    for firm in firms:
        check_operator(firm)
        for account in ("reserve", "fund"):
            previous = prior.get(firm["id"], {}).get("closing_" + account, 0)
            equal(firm["opening_" + account], previous, f"{year} {firm['id']} opening {account}")
        visit, deposit = firm["visit_cost"], firm["deposit_support"]
        require(
            min(visit, deposit) >= 0 and visit + deposit <= firm["contract"] + 1e-7,
            f"{year} unsupported visit or deposit",
        )
    equal(
        fsum(f["visit_power"] for f in firms),
        fsum(m["visit_gwh"] for m in months),
        f"{year} crew meter",
    )
    equal(fsum(f["contract"] for f in firms), row["contract"], f"{year} operator contracts")
    equal(fsum(m["contract_paid_m"] for m in months), row["contract"], f"{year} paid contracts")


def check_orders(policy, totals, orders, operators, port_room):
    """One shared ceiling. Only the previous year's operating services can add port space."""
    year = totals["year"]
    packages = policy["packages"]
    left, right = packages[FIRST], packages[SECOND]
    expected = left.keys() | right.keys()
    require(
        len(orders) == len(expected) and {r["id"] for r in orders} == expected,
        f"{year} missing or duplicate industry",
    )
    require({f["id"] for f in operators} == expected, f"{year} operator coverage")
    requested = fsum(r["request_m"] for r in orders)
    for order in orders:
        k = order["id"]
        weight = (left.get(k, 0) + right.get(k, 0)) / 2
        equal(order["request_m"], requested * weight, f"{year} {k} pooled order")
    capital = fsum(r["capital_m"] for r in orders)
    equal(totals["committed"], capital, f"{year} public capital")
    programme = capital + totals["training"] + totals["overlap"] + totals["protection"]
    require(programme <= CAP_M + 1e-7, f"{year} pooled programme cap")
    equal(
        programme + totals["contract"] + totals["legacy"],
        policy["annual_ceiling_m"],
        f"{year} shared allowance",
    )
    used = fsum(r["port"] for r in orders) + fsum(f["visit_parts"] for f in operators)
    require(used <= port_room + 1e-7, f"{year} premature or excess port capacity")
    customs = fsum(f["installed"] * f["activity"] for f in operators if f["id"] == "customs")
    freight = fsum(f["delivered"] for f in operators if f["id"] == "freight")
    equal(totals["freight_handled_t"], freight, f"{year} freight")
    # The national order book allows 15 tonnes per active customs unit next year.
    return 15 * customs + policy["extensions"]["hub_share"] * freight


def freight_trial(config, annual, comparison, years):
    require(
        config["package"] == CASE
        and config["first_percent"] == 50
        and config["cell"] == CELL
        and config["programme_cap_m"] == CAP_M,
        "wrong paired case",
    )
    require([r["year"] for r in annual] == years, "case horizon or order")
    require([r["year"] for r in comparison] == years, "freight comparison horizon or order")
    require(annual[0] == comparison[0], "freight changed outcomes before operations began")
    require(annual != comparison, "the restricted port trial no longer exercises the freight link")


def reconcile(inputs, case):
    policy = json.loads((inputs / "policy.json").read_bytes())
    years = list(range(policy["start"], policy["start"] + policy["years"]))
    workload = json.loads((inputs / "workload.json").read_bytes())
    city = list(
        records(inputs / "city.csv", ("metropolitan_option", "district_option", "local_condition"))
    )
    city.extend(
        records(inputs / "city-tail.csv", ("metropolitan_option", "district_option", "local_condition"))
    )
    annual = list(records(case / "annual.csv"))
    require(years and [r["year"] for r in city] == years, "city horizon or order")
    comparison = list(records(case / "without_hub_effect.csv"))
    config = json.loads((case / "case.json").read_bytes())
    freight_trial(config, annual, comparison, years)
    window = json.loads((inputs.parent / "sweep/design.json").read_bytes())["axes"]["port_capacity_t"][
        "years"
    ]
    periods = {(y, m) for y in years for m in range(1, 13)}
    monthly = {}
    payments = defaultdict(list)
    firms = defaultdict(list)
    orders = defaultdict(list)
    for row in records(case / "applications.csv", ("id", "path", "limit", "unit", "skill")):
        orders[row["year"]].append(row)
    for row in records(case / "monthly.csv"):
        key = row["year"], row["month"]
        require(key not in monthly, f"duplicate month {key}")
        monthly[key] = row
    for row in records(case / "transactions.csv", ("item", "payer", "recipient")):
        payments[row["year"], row["month"]].append(row)
    for row in records(case / "firms.csv", ("id", "visit_limit")):
        firms[row["year"]].append(row)
    require(monthly.keys() == payments.keys() == periods, "missing or extra ledger period")
    require(firms.keys() == orders.keys() == set(years), "missing or extra operator year")
    previous = 0
    for account, totals in zip(city, annual, strict=True):
        y = totals["year"]
        months = [monthly[y, m] for m in range(1, 13)]
        for row in months:
            reconcile_month(row, payments[y, row["month"]], account)
        prior = {f["id"]: f for f in firms.get(y - 1, ())}
        reconcile_year(totals, months, firms[y], workload, prior)
        base = (
            config["settings"]["port_capacity_t"]
            if window[0] <= y <= window[1]
            else policy["freight"]["import_capacity_t"]
        )
        previous = check_orders(policy, totals, orders[y], firms[y], base + previous)
    return len(periods)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="directory containing the five sibling Git checkouts")
    parser.add_argument(
        "--pins-only", action="store_true", help="verify the frozen companion inputs only"
    )
    args = parser.parse_args()
    root = args.root.resolve()
    study = root / "cylinder_seal/national"
    try:
        count = pins(study)
        if args.pins_only:
            print(f"Verified {count} pinned snapshots only")
            return
        require(
            (study / "synergy/case.py").is_file(),
            "This Cylinder Seal checkout predates paired cases. Update it or use --pins-only.",
        )
        readers(root)
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "case"
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "synergy.case",
                    str(out),
                    "--first",
                    FIRST,
                    "--second",
                    SECOND,
                    "--percent",
                    "50",
                    "--cell",
                    str(CELL),
                    "--limit",
                    str(CAP_M),
                ],
                cwd=study,
                check=True,
            )
            months = reconcile(study / "inputs", out)
    except (KeyError, OSError, ValueError, TypeError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Workspace check failed: {exc}\n")
    print(f"Verified five README routes, {count} pinned snapshots and {months} months of {CASE}")


if __name__ == "__main__":
    main()
