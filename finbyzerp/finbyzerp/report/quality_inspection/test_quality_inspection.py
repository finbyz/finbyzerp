import unittest
from unittest.mock import patch

import frappe
from finbyzerp.finbyzerp.report.quality_inspection import quality_inspection as report


class TestQualityInspectionReport(unittest.TestCase):
    def test_missing_custom_fields_and_inspection_without_readings(self):
        class Meta:
            def has_field(self, field):
                return False

        rows = [frappe._dict(name="QI", item_code="Item", item_group="Group", specification=None),
                frappe._dict(name="QI-READING", item_code="Item", item_group="Group",
                             specification="Finish", reading_value="PASS")]
        with (patch.object(frappe, "get_meta", return_value=Meta()),
              patch.object(frappe.db, "sql", return_value=rows) as sql):
            columns, data = report.execute({"from_date": "2026-11-01", "to_date": "2026-11-25"})
        self.assertIn("NULL as `lot_number`", sql.call_args.args[0])
        self.assertIn("item.item_group as item_group", sql.call_args.args[0])
        self.assertEqual(len(data), 2)
        self.assertNotIn(None, data[0])
        self.assertEqual(data[1]["Finish"], "PASS")
        self.assertEqual({c["fieldname"] for c in columns if c.get("hidden")},
                         {"lot_no", "type_of_quality", "type_of_report", "shade"})
