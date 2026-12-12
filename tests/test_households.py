"""Audit a complete synthetic export, including a simultaneous draw, deposit and shortfall."""

import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from execution_receipts.households import AREAS, GROUPS, MONTHS, WALLET, verify


def export(folder, areas=("Iraq",), corrupt=None):
    wallets, ledger, transactions = [], [], []
    for i, (year, month) in enumerate(MONTHS):
        period = {"year": year, "month": month}
        for area in areas:
            for group, values in zip(
                GROUPS,
                (
                    (1, 0, 95, 5, 100, 110, 0, 0, 100, 10, 0),
                    (1, 1000 - i, 100, 0, 100, 101, 1, 0, 101, 0, 999 - i),
                    (1, 2200 + i, 105, -5, 100, 99, 0, 1, 99, 0, 2201 + i),
                ),
                strict=True,
            ):
                fields = {k: v / len(areas) for k, v in zip(WALLET, values, strict=True)}
                wallets.append(dict(period, area=area, group=group, **fields))
        ledger.append(
            dict(
                period,
                savings_draw_m=1,
                savings_deposit_m=1,
                savings_m=3200,
                actual_purchases_m=300,
                household_gap_m=10,
                cash_target_m=310,
                unmet_survey_m=11,
                redirected_m=5,
                transfers_m=125,
            )
        )
        for item, source, to, amount in (
            ("salary", "central", "households", 250),
            ("transfers", "central", "households", 50),
            ("prior household savings", "household reserves", "households", 1),
            ("household purchases", "households", "firms", 300),
            ("household savings deposit", "households", "household reserves", 1),
            ("transfers outside household coverage", "central", "unclassified recipients", 75),
            ("tax", "firms", "central", 5),
        ):
            transactions.append(dict(period, item=item, payer=source, recipient=to, usd_m=amount))
    if corrupt:
        corrupt(wallets, ledger, transactions)
    for name, rows in (("wallets", wallets), ("monthly", ledger), ("transactions", transactions)):
        with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, rows[0])
            writer.writeheader()
            writer.writerows(rows)


class Households(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)

    def test_both_geographies_and_full_horizon(self):
        for areas in (("Iraq",), AREAS):
            export(self.folder, areas)
            self.assertEqual(verify(self.folder), len(areas) * 3)

    def test_guarded_redirection_uses_cash_transfers_and_protects_donor(self):
        def guard_limits_move(w, m, t):
            # The higher-income group needs all its target. Only 5 of the planned 10 can move.
            for row in w[2::3]:
                row.update(target_m=100, spent_m=100, deposit_m=0, opening_m=2200, closing_m=2200)
            for i, row in enumerate(m):
                row.update(
                    savings_deposit_m=0, savings_m=3199 - i, actual_purchases_m=301, cash_target_m=311
                )
            for row in t:
                if row["item"] == "household savings deposit":
                    row["usd_m"] = 0
                if row["item"] == "household purchases":
                    row["usd_m"] = 301

        export(self.folder, corrupt=guard_limits_move)
        path = self.folder / "case.json"
        config = {"wallet_rule": ["national", 0.2, True], "household_transfer_share": 0.4}
        path.write_text(json.dumps(config))
        self.assertEqual(verify(self.folder), 3)
        for key, value, reason in (
            ("wallet_rule", ["national", 0.2, False], "transfer rule"),
            ("household_transfer_share", 1, "transfer share"),
        ):
            path.write_text(json.dumps(config | {key: value}))
            with self.assertRaisesRegex(ValueError, reason):
                verify(self.folder)

    def test_area_budget_cannot_be_pooled_silently(self):
        def leak(wallets, ledger, transactions):
            # National balances still match, as do both individual cash identities.
            for row, sign in ((wallets[0], 1), (wallets[3], -1)):
                row["receipts_m"] += sign
                row["redirect_m"] -= sign

        export(self.folder, AREAS, leak)
        with self.assertRaisesRegex(ValueError, "net redirection"):
            verify(self.folder)

    def test_false_income_excess_draw_and_reset(self):
        for reason, change in (
            ("income", lambda w, m, t: w[0].update(receipts_m=99)),
            ("spending", lambda w, m, t: w[0].update(spent_m=110, gap_m=0)),
            ("draw", lambda w, m, t: w[1].update(draw_m=2)),
            ("opening", lambda w, m, t: w[37].update(opening_m=1000)),
            ("initial", lambda w, m, t: w[1].update(opening_m=900)),
            ("invalid", lambda w, m, t: w[0].update(gap_m="NaN")),
            ("duplicate wallet", lambda w, m, t: w[0].update(group=w[1]["group"])),
            ("extra month", lambda w, m, t: m.pop()),
            ("household_gap_m", lambda w, m, t: m[0].update(household_gap_m=0)),
            ("postings deposit", lambda w, m, t: t.pop(4)),
            ("wrong parties", lambda w, m, t: t[0].update(payer="unidentified")),
            ("wrong parties", lambda w, m, t: t[5].update(recipient="households")),
            ("transfers_m", lambda w, m, t: m[0].update(transfers_m=50)),
            ("redirected_m", lambda w, m, t: m[0].update(redirected_m=55)),
            ("postings receipts", lambda w, m, t: t[0].update(usd_m=300)),
            ("exceed transfers", lambda w, m, t: (t[0].update(usd_m=296), t[1].update(usd_m=4))),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                export(self.folder, corrupt=change)
                verify(self.folder)
