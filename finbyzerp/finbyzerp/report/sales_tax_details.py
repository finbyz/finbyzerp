"""Read current item-wise invoice taxes, with fallback for restored legacy invoices."""

import json

import frappe
from frappe import _
from frappe.utils import flt
from india_compliance.gst_india.constants import GST_ACCOUNT_FIELDS
from india_compliance.gst_india.utils import get_gst_accounts_by_type


def get_sales_tax_rows(invoice_names):
    invoice_names = tuple(set(invoice_names))
    if not invoice_names:
        return []
    tax_rows = frappe.get_all(
        "Sales Taxes and Charges",
        filters={"parent": ["in", invoice_names], "parenttype": "Sales Invoice", "docstatus": 1},
        fields=["name", "parent", "account_head", "description", "charge_type", "rate",
                "tax_amount", "base_tax_amount_after_discount_amount", "item_wise_tax_detail"],
        order_by="idx asc",
    )
    details = frappe.db.sql(
        """SELECT detail.tax_row, item.item_code, item.item_name, detail.rate,
                  detail.amount, detail.taxable_amount
             FROM `tabItem Wise Tax Detail` detail
             INNER JOIN `tabSales Invoice Item` item
                ON item.name = detail.item_row AND item.parent = detail.parent
            WHERE detail.parenttype = 'Sales Invoice' AND detail.parent IN %(invoices)s""",
        {"invoices": invoice_names}, as_dict=True,
    )
    by_tax = {}
    for detail in details:
        # The legacy reports aggregate repeated item codes. Sum amounts exactly once;
        # use a taxable-value-weighted rate when repeated rows have different rates.
        key = detail.item_code or detail.item_name
        values = by_tax.setdefault(detail.tax_row, {}).setdefault(key, [0.0, 0.0, 0.0, 0.0])
        weight = abs(flt(detail.taxable_amount))
        values[0] += flt(detail.rate) * weight
        values[1] += flt(detail.amount)
        values[2] += weight
        values[3] = flt(detail.rate)
    for row in tax_rows:
        if row.name in by_tax:
            row.item_wise_tax_detail = json.dumps({
                code: [value[0] / value[2] if value[2] else value[3], value[1]]
                for code, value in by_tax[row.name].items()
            })
    return tax_rows


def get_hsn_tax_accounts(item_list, columns, company):
    accounts = get_gst_accounts_by_type(company, "Output")
    gst_accounts = {accounts.get(field) for field in GST_ACCOUNT_FIELDS if accounts.get(field)}
    cess_accounts = {accounts.get(field) for field in ("cess_account", "cess_non_advol_account") if accounts.get(field)}
    included = {(item.parent, item.item_code) for item in item_list}
    itemised, account_columns, rates = {}, set(), {}
    for row in get_sales_tax_rows(item.parent for item in item_list):
        if row.account_head not in gst_accounts or not row.item_wise_tax_detail:
            continue
        for item_code, tax in frappe.parse_json(row.item_wise_tax_detail).items():
            key = (row.parent, item_code)
            if key not in included:
                continue
            rate, amount = tax if isinstance(tax, list) else (tax, 0)
            detail = itemised.setdefault(key, {}).setdefault(row.account_head, frappe._dict(tax_amount=0))
            detail.tax_amount += flt(amount)
            if amount:
                account_columns.add(row.account_head)
            if row.account_head not in cess_accounts:
                rates[key] = rates.get(key, 0) + flt(rate)
    tax_columns = sorted(account_columns)
    for account in tax_columns:
        columns.append(dict(label=account, fieldname=frappe.scrub(account), fieldtype="Float", width=110))
    for item in item_list:
        item.tax_rate = rates.get((item.parent, item.item_code), 0)
    return itemised, tax_columns
