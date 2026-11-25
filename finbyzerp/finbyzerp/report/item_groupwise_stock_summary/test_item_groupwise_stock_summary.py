import unittest
from types import SimpleNamespace
from unittest.mock import patch

import frappe
from finbyzerp.finbyzerp.report.item_groupwise_stock_summary import item_groupwise_stock_summary as report


class TestItemGroupwiseStockSummary(unittest.TestCase):
    def test_current_account_types_and_side_filters(self):
        accounts = [frappe._dict(company="Company", account_type=kind, cgst_account=account)
                    for kind, account in [("Input", "Input"), ("Output", "Output"),
                                          ("Purchase Reverse Charge", "RCM")]]
        purchase_rows = [{"item_code": "Item", "amount": 100, "input_amount": 9,
                          "rcm_amount": 4, "freight_amount": 10},
                         {"item_code": None, "item_name": "Opening Invoice Item", "amount": 50}]
        sales_rows = [{"item_code": "Item", "amount": 200, "output_amount": 18}]
        for purchase, sales, expected_net, expected_tax in [(1, 0, 150, 13), (0, 1, 200, 18),
                                                           (1, 1, 350, 31), (0, 0, 350, 31)]:
            with self.subTest(purchase=purchase, sales=sales):
                with (patch.object(frappe, "get_cached_doc", return_value=SimpleNamespace(gst_accounts=accounts)),
                      patch.object(report, "purchase_execute", return_value=([], purchase_rows)),
                      patch.object(report, "sales_execute", return_value=([], sales_rows)),
                      patch.object(report, "get_column_key", side_effect=lambda account, cache: account.lower())):
                    amounts, taxes = report.get_item_map(frappe._dict(
                        company="Company", purchase=purchase, sales=sales))
                self.assertEqual(sum(amounts.values()), expected_net)
                self.assertEqual(sum(taxes.values()), expected_tax)
