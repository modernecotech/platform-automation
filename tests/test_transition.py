import unittest

from execution_receipts.transition import CONTRACT, RESIDUALS, check, validate_inputs


class TransitionContract(unittest.TestCase):
    def test_source_and_profile_compatibility(self):
        sources = {"city": ["2027", "Baghdad", "assumed", "GWh/year", "R2"]}
        validate_inputs(sources, {"contract": CONTRACT})
        with self.assertRaises(ValueError):
            validate_inputs(sources, {"contract": "iraq.transition/2"})
        with self.assertRaises(ValueError):
            validate_inputs({"city": ["2027", "", "assumed", "GWh/year", "R2"]})

    def test_do_not_lose_a_shortage_or_spend_twice(self):
        row = dict.fromkeys(("reserves_m debt_m credit_m arrears_m employment storage_loss_gwh "
                             "spill_mm3 legacy_m stocks_t residual_waste_t solar_gwh power_imports_gwh "
                             "network_loss_gwh curtailed_gwh reused_mm3 training_m overlap_m protection_m").split(), 0)
        row.update({r + "_residual": 0 for r in RESIDUALS})
        row.update(year=2027, month=1, load_gwh=12, served_gwh=8, generation_gwh=8, unserved_gwh=4,
                   water_need_mm3=4, water_short_mm3=1, withdrawn_mm3=3, ceiling_m=10, capital_m=10)
        check(row)
        for key in ("water_short_mm3", "unserved_gwh", "legacy_m", "cash_residual", "debt_m"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                check(row | {key: row[key] - 1})

    def test_unfunded_service_is_not_a_balanced_operator(self):
        from execution_receipts.transition import check_operator
        row = dict(activity=.4, resource_limit=.6, fee=3, contract=2, draw=1,
                   cash_cost=5, tax=0, renewal_deposit=1, reserve=0, worker=0,
                   citizen=0, retained_profit=0, opening_fund=2, renewal_paid=2,
                   closing_fund=1, opening_reserve=2, closing_reserve=1)
        check_operator(row)
        for field in ("contract","opening_fund","resource_limit","opening_reserve"):
            with self.assertRaises(ValueError):
                check_operator(row | {field:0})
        with self.assertRaisesRegex(ValueError,"distribution"):
            check_operator(row | {"cash_cost":4, "worker":1})

    def test_prevent_inert_shortage(self):
        from execution_receipts.transition import check_shortage
        keys = ("reliability", "ai_users", "employment", "nonfarm_sales", "access")
        normal, outage = dict.fromkeys(keys,1), dict.fromkeys(keys,0)
        check_shortage(normal,outage)
        for k in keys:
            with self.assertRaisesRegex(ValueError,k):
                check_shortage(normal,outage | {k:1})
