import json
import unittest
from unittest.mock import patch

import frappe
from finbyzerp.finbyzerp.report import sales_tax_details as report


class TestSalesTaxDetails(unittest.TestCase):
    def test_current_details_replace_legacy_values_without_double_counting(self):
        taxes = [frappe._dict(name="TAX", parent="INV", item_wise_tax_detail='{"Item": [9, 999]}'),
                 frappe._dict(name="OLD", parent="INV-OLD", item_wise_tax_detail='{"Old": [9, 90]}')]
        details = [frappe._dict(tax_row="TAX", item_code="Item", rate=9, amount=540, taxable_amount=6000),
                   frappe._dict(tax_row="TAX", item_code="Item", rate=9, amount=270, taxable_amount=3000)]
        with (patch.object(frappe, "get_all", return_value=taxes),
              patch.object(frappe.db, "sql", return_value=details)):
            actual = report.get_sales_tax_rows(["INV", "INV-OLD"])
        self.assertEqual(json.loads(actual[0].item_wise_tax_detail), {"Item": [9, 810]})
        self.assertEqual(json.loads(actual[1].item_wise_tax_detail), {"Old": [9, 90]})

    def test_hsn_combines_cgst_sgst_and_excludes_freight_from_gst_rate(self):
        rows = [frappe._dict(parent="INV", account_head=account,
                             item_wise_tax_detail=json.dumps({"Item": [rate, amount]}))
                for account, rate, amount in [("CGST", 9, 540), ("SGST", 9, 540), ("Freight", 1, 60)]]
        item = frappe._dict(parent="INV", item_code="Item")
        columns = []
        with (patch.object(report, "get_sales_tax_rows", return_value=rows),
              patch.object(report, "get_gst_accounts_by_type", return_value=frappe._dict(
                  cgst_account="CGST", sgst_account="SGST"))):
            amounts, accounts = report.get_hsn_tax_accounts([item], columns, "Company")
        self.assertEqual(item.tax_rate, 18)
        self.assertEqual(accounts, ["CGST", "SGST"])
        self.assertEqual(sum(d.tax_amount for d in amounts[("INV", "Item")].values()), 1080)

    def test_no_invoices_does_not_query_all_taxes(self):
        with patch.object(frappe, "get_all") as query:
            self.assertEqual(report.get_sales_tax_rows([]), [])
        query.assert_not_called()
