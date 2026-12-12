"""Exercise the reader and reconciliation checks without companion checkouts."""

import json
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from execution_receipts import transition, workspace


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.study = self.root / "cylinder_seal" / "national"
        self.inputs = self.study / "inputs"
        self.inputs.mkdir(parents=True)
        (self.study / "README.md").write_text("# Study")
        (self.study.parent / "README.md").write_text("[Study](national/README.md)")
        for owner in workspace.OWNERS:
            repo = self.root / owner
            repo.mkdir()
            (repo / "README.md").write_text(
                "[National report](https://github.com/modernecotech/cylinder_seal/tree/main/national/#results)"
            )

    def test_documented_route_must_reach_a_real_national_reader(self):
        workspace.readers(self.root)
        path = self.root / "EcoCollect/README.md"
        valid = path.read_text()
        for broken in (
            valid.replace("/#results", "/missing/"),
            valid.replace("/national/", "/national/../"),
            valid.replace("github.com", "other.invalid"),
            "No link",
        ):
            path.write_text(broken)
            with self.subTest(broken=broken), self.assertRaisesRegex(ValueError, "EcoCollect"):
                workspace.readers(self.root)

    @patch("execution_receipts.workspace.subprocess.run")
    def test_upstream_failure_propagates_without_refresh(self, execute):
        manifest = self.inputs / "snapshots.json"
        sample = {"revisions": dict.fromkeys(workspace.OWNERS, "0" * 40), "snapshots": {}}
        manifest.write_text(json.dumps(sample))
        contract = self.inputs / "transition.py"
        contract.write_text("# different checks")
        with self.assertRaisesRegex(ValueError, "contract"):
            workspace.pins(self.study)
        execute.assert_not_called()
        contract.write_bytes(Path(transition.__file__).read_bytes())
        execute.side_effect = subprocess.CalledProcessError(1, "sync_inputs.py")
        with self.assertRaises(subprocess.CalledProcessError):
            workspace.pins(self.study)
        self.assertEqual(execute.call_args.args[0][1:], ["-B", "sync_inputs.py"])
        self.assertTrue(execute.call_args.kwargs["check"])
        execute.reset_mock()
        del sample["revisions"]["OpenSourceRail"]
        manifest.write_text(json.dumps(sample))
        with self.assertRaisesRegex(ValueError, "missing companion"):
            workspace.pins(self.study)
        execute.assert_not_called()


class ExportedAccounts(unittest.TestCase):
    def setUp(self):
        self.month = dict.fromkeys(
            [
                "reserves_m",
                "debt_m",
                "credit_m",
                "arrears_m",
                "employment",
                "storage_loss_gwh",
                "spill_mm3",
                "legacy_m",
                "stocks_t",
                "residual_waste_t",
                "solar_gwh",
                "power_imports_gwh",
                "network_loss_gwh",
                "curtailed_gwh",
                "reused_mm3",
                "training_m",
                "overlap_m",
                "protection_m",
                "capital_m",
                "load_gwh",
                "served_gwh",
                "generation_gwh",
                "unserved_gwh",
                "water_need_mm3",
                "water_short_mm3",
                "withdrawn_mm3",
            ],
            0,
        )
        self.month.update({name + "_residual": 0 for name in transition.RESIDUALS})
        self.month.update(
            year=2030,
            month=1,
            ceiling_m=1,
            contract_m=1,
            contract_paid_m=1,
            rail_gwh=0,
            host_gwh=0.001,
            principal_m=2,
            obligations_m=10,
            delayed_m=1,
            arrears_paid_m=0.25,
        )
        self.city = {
            "rail_capital_usd": 60e6,
            "integrated_public_cash_usd": 96e6,
            "rail_annual_grid_gwh": 0,
            "city_records_host_kwh": 12000,
        }
        self.payments = [
            {"item": name, "usd_m": amount, "payer": "central", "recipient": "firms"}
            for name, amount in [
                ("rail capital", 5),
                ("Baghdad service", 3),
                ("paid service contracts", 1),
                ("other", 2.25),
            ]
        ]
        self.payments.append(
            {"item": "delayed settlement", "usd_m": 0, "payer": "supplier escrow", "recipient": "firms"}
        )

    def test_city_charge_must_include_rail_once_and_host_must_use_gwh(self):
        verify = workspace.reconcile_month
        verify(self.month, self.payments, self.city)
        for item, change, reason in [
            (0, {"usd_m": 10}, "rail capital"),
            (1, {"usd_m": 8}, "Baghdad service"),
            (1, {"recipient": "other"}, "parties"),
        ]:
            changed = self.payments.copy()
            changed[item] = changed[item] | change
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify(self.month, changed, self.city)
        for key in ("rail_gwh", "host_gwh"):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "electricity"):
                verify(self.month | {key: 1000}, self.payments, self.city)

    def test_duplicate_or_renamed_payment(self):
        for name, reason in [("rail capital", "duplicate"), ("additional capital", "central payments")]:
            extra = self.payments[0] | {"item": name}
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, reason):
                workspace.reconcile_month(self.month, self.payments + [extra], self.city)

    def test_ai_and_crew_power_stay_separate_and_visits_use_the_contract(self):
        year = {"year": 2030, "ai_users": 10000, "ai_power": 1.5, "contract": 12}
        workload = {"it_kwh_per_user_year": 100, "pue": 1.5, "max_facility_gwh_year": 2}
        month = {"ai_gwh": 0.125, "visit_gwh": 0.25, "contract_paid_m": 1}
        firm = {
            "id": "repair",
            "activity": 0.5,
            "resource_limit": 0.5,
            "fee": 0,
            "contract": 12,
            "draw": 0,
            "cash_cost": 10,
            "tax": 0,
            "renewal_deposit": 2,
            "reserve": 0,
            "worker": 0,
            "citizen": 0,
            "retained_profit": 0,
            "opening_fund": 0,
            "renewal_paid": 0,
            "closing_fund": 2,
            "opening_reserve": 0,
            "closing_reserve": 0,
            "visit_power": 3,
            "visit_cost": 4,
            "deposit_support": 2,
        }
        verify = workspace.reconcile_year
        verify(year, [month] * 12, [firm], workload, {})
        for account in ("fund", "reserve"):
            prior = {"repair": {"closing_" + account: 1}}
            with (
                self.subTest(account=account),
                self.assertRaisesRegex(ValueError, "opening " + account),
            ):
                verify(year, [month] * 12, [firm], workload, prior)
        for key, reason in [
            ("ai_gwh", "metered AI"),
            ("visit_gwh", "crew meter"),
            ("contract_paid_m", "paid contracts"),
        ]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, reason):
                verify(year, [month | {key: 0}] * 12, [firm], workload, {})
        with self.assertRaisesRegex(ValueError, "unsupported visit"):
            verify(year, [month] * 12, [firm | {"visit_cost": 11}], workload, {})
        with self.assertRaisesRegex(ValueError, "repeated operator"):
            verify(year, [month] * 12, [firm, firm], workload, {})
        with self.assertRaisesRegex(ValueError, "AI capacity"):
            verify(year, [month] * 12, [firm], workload | {"max_facility_gwh_year": 1}, {})

    def test_restricted_port_comparison_must_exercise_the_link_after_year_one(self):
        config = {
            "package": workspace.CASE,
            "first_percent": 50,
            "cell": workspace.CELL,
            "programme_cap_m": workspace.CAP_M,
        }
        years = [2027, 2028]
        rows = [{"year": y, "committed": 100} for y in years]
        control = [rows[0], rows[1] | {"committed": 99}]
        verify = workspace.freight_trial
        verify(config, rows, control, years)
        for invalid, reason in [
            (rows, "no longer exercises"),
            (control[:1], "comparison horizon"),
            ([rows[0] | {"committed": 99}, rows[1]], "before operations began"),
        ]:
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                verify(config, rows, invalid, years)
        with self.assertRaisesRegex(ValueError, "wrong paired case"):
            verify(config | {"programme_cap_m": 260}, rows, control, years)

    def test_pool_budget_and_lag_freight(self):
        policy = {
            "packages": {workspace.FIRST: {"storage": 1}, workspace.SECOND: {"freight": 1}},
            "annual_ceiling_m": 1000,
            "extensions": {"hub_share": 0.1},
        }
        totals = {
            "year": 2027,
            "training": 6,
            "overlap": 2,
            "protection": 2,
            "committed": 120,
            "legacy": 700,
            "contract": 170,
            "freight_handled_t": 500,
        }
        orders = [
            {"id": k, "request_m": 60, "capital_m": 60, "port": 2000} for k in ("storage", "freight")
        ]
        operators = [
            {"id": "freight", "visit_parts": 500, "delivered": 500},
            {"id": "storage", "visit_parts": 0},
        ]
        verify = workspace.check_orders
        self.assertEqual(verify(policy, totals, orders, operators, 4500), 50)
        with self.assertRaisesRegex(ValueError, "port capacity"):
            verify(policy, totals, orders, operators, 4450)
        with self.assertRaisesRegex(ValueError, "pooled programme cap"):
            verify(policy, totals | {"training": 7, "legacy": 699}, orders, operators, 4500)
        with self.assertRaisesRegex(ValueError, "shared allowance"):
            verify(policy, totals | {"legacy": 1700}, orders, operators, 4500)
        with self.assertRaisesRegex(ValueError, "pooled order"):
            verify(policy, totals, [orders[0] | {"request_m": 120}, orders[1]], operators, 4500)
        with self.assertRaisesRegex(ValueError, "duplicate industry"):
            verify(policy, totals, [orders[0], orders[0]], operators, 4500)
        with self.assertRaisesRegex(ValueError, "operator coverage"):
            verify(policy, totals, orders, operators[:1], 4500)
