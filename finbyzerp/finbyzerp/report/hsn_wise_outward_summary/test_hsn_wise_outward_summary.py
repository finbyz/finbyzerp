import json
import unittest
from unittest.mock import patch

import frappe
from finbyzerp.finbyzerp.report.hsn_wise_outward_summary import hsn_wise_outward_summary as report


class TestOutwardSummaryExport(unittest.TestCase):
    def test_export_preserves_tax_amounts_and_omits_total_row(self):
        accounts = frappe._dict(cgst_account="CGST", sgst_account="SGST", igst_account=None, cess_account=None)
        rows = [{"gst_hsn_code": "4418", "description": "Doors", "stock_uom": "Nos",
                 "stock_qty": 2, "tax_rate": 18, "taxable_amount": 6000,
                 "cgst": 540, "sgst": 540}, {"gst_hsn_code": "Total"}, {}]
        with (patch.object(report, "get_gst_accounts_by_type", return_value=accounts),
              patch.object(report, "get_company_gstin_number", return_value="24TEST"),
              patch.object(frappe, "get_system_settings", return_value="Banker's Rounding")):
            result = report.get_json(json.dumps({"company": "Company", "company_gstin": "24TEST",
                                                 "from_date": "2026-11-01", "to_date": "2026-11-25"}),
                                     "HSN WISE OUTWARD SUMMARY", json.dumps(rows))
        self.assertEqual(result["filename"], "hsn_wise_outward_summary.json")
        self.assertEqual(result["data"]["fp"], "112026")
        exported = result["data"]["hsn"]["data"]
        self.assertEqual(len(exported), 1)
        self.assertEqual((exported[0]["txval"], exported[0]["camt"], exported[0]["samt"]), (6000, 540, 540))

    def test_plain_filters_with_no_invoices(self):
        with (patch.object(report.erpnext, "get_company_currency", return_value="INR"),
              patch.object(report, "get_items", return_value=[])):
            columns, rows = report.execute({"company": "Company"})
        self.assertTrue(columns)
        self.assertEqual(rows, [])
