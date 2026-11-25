# Copyright (c) 2013, Finbyz and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
import functools
from frappe import _
from frappe.utils import flt
from erpnext.accounts.report.item_wise_purchase_register.item_wise_purchase_register import execute as purchase_execute
from erpnext.accounts.report.item_wise_sales_register.item_wise_sales_register import (
    execute as sales_execute,
    get_column_key,
)
from india_compliance.gst_india.constants import GST_ACCOUNT_FIELDS

def execute(filters=None):
	filters = frappe._dict(filters or {})
	columns, data = [], []
	columns = get_columns(filters) 
	data = get_data(filters)
	return columns, data

def cmp(x, y):
   return (x > y) - (x < y)


def get_data(filters):
	item_group = get_item_group(filters)

	if not item_group:
		return None
	item_group = filter_item_group(filters, item_group)

	out = prepare_data(filters, item_group)
	data = get_final_out(filters, out)

	return data

def get_group_map(out):
	sorted_out = sorted(out, key = lambda i: (i['indent'],i['parent_item_group']),reverse=True)
	item_group_map = {}		

	for row in sorted_out:
		if row.is_group ==1 and item_group_map.get(row.item_group):
			row.net_amount = item_group_map.get(row.item_group).net_amount
			row.tax_amount = item_group_map.get(row.item_group).tax_amount
			row.total_amount = item_group_map.get(row.item_group).total_amount
		if row.parent_item_group:
			item_group_map.setdefault(row.parent_item_group, frappe._dict({
					"net_amount": 0.0,"tax_amount": 0.0,"total_amount":0.0
				}))
			item_group_dict = item_group_map[row.parent_item_group]
			item_group_dict.net_amount += flt(row.net_amount)
			item_group_dict.tax_amount += flt(row.tax_amount)
			item_group_dict.total_amount += flt(row.total_amount)
	
	return item_group_map

def get_final_out(filters, out):
	data = []
	item_group_map = get_group_map(out)
	for row in out:
		if row.is_group and item_group_map.get(row.item_group):
			row.net_amount = item_group_map.get(row.item_group).net_amount
			row.tax_amount = item_group_map.get(row.item_group).tax_amount
			row.total_amount = item_group_map.get(row.item_group).total_amount
		data.append(row)

	return data
		

def get_item_group(filters):
	item_group = frappe.db.sql("""
		select 
			name, parent_item_group, 1 as is_group
		from
			`tabItem Group`
		order by lft""", as_dict=True)

	item = frappe.db.sql("""
		select 
			name, item_code, item_name, item_group as parent_item_group, 0 as is_group
		from
			`tabItem`
		""", as_dict=True)
	
	item_map, item_tax_map = get_item_map(filters)
	item.append(frappe._dict({"name":"Opening Invoice Item","item_code":"Opening Invoice Item","item_name":"Opening Invoice Item",
			"parent_item_group":"All Item Groups","is_group":0}))
	nt = 0
	for data in item:
		data.net_amount = item_map.get(data.name) or (0)
		data.tax_amount = item_tax_map.get(data.name) or (0)
		data.total_amount = data.net_amount + data.tax_amount
		nt += data.net_amount
	return (item_group + item)
	

def get_item_map(filters):
    # Use current invoice registers for item amounts and tax allocation.
    # Never pass grouping through: subtotal rows would be counted twice.
    report_filters = frappe._dict(filters.copy())
    report_filters.pop("group_by", None)
    report_filters.pop("show_total_row", None)
    settings = frappe.get_cached_doc("GST Settings")
    account_keys = {}
    item_map, item_tax_map = {}, {}
    purchase_only = filters.get("purchase") and not filters.get("sales")
    sales_only = filters.get("sales") and not filters.get("purchase")
    reports = []
    if not sales_only:
        reports.append((purchase_execute, {"Input", "Purchase Reverse Charge"}))
    if not purchase_only:
        reports.append((sales_execute, {"Output", "Sales Reverse Charge", "Output Refund"}))

    for report, account_types in reports:
        accounts = {
            row.get(field)
            for row in settings.gst_accounts
            if row.company == filters.company and row.account_type in account_types
            for field in GST_ACCOUNT_FIELDS
            if row.get(field)
        }
        tax_fields = {get_column_key(account, account_keys) + "_amount" for account in accounts}
        rows = report(report_filters.copy())[1]
        for row in rows:
            item_code = row.get("item_code")
            if not item_code and row.get("item_name") == "Opening Invoice Item":
                item_code = "Opening Invoice Item"
            if not item_code:
                continue
            item_map[item_code] = item_map.get(item_code, 0) + flt(row.get("amount"))
            item_tax_map[item_code] = item_tax_map.get(item_code, 0) + sum(
                flt(row.get(field)) for field in tax_fields
            )
    return item_map, item_tax_map

def filter_item_group(filters,item_group, depth=10):
	parent_children_map = {}
	item_group_by_name = {}
	
	for d in item_group:
		item_group_by_name[d.name] = d
		parent_children_map.setdefault(d.parent_item_group or None, []).append(d)
	
	non_unique_filtered_item_group = []
	filtered_item_group = []

	def add_to_list(parent, level):

		if level < depth:
			children = parent_children_map.get(parent) or []
			sort_item_group(children, is_root=True if parent==None else False)

			for child in children:
				child.indent = level
				if child.get('name') not in non_unique_filtered_item_group:
					filtered_item_group.append(child)
					non_unique_filtered_item_group.append(child.name)
				add_to_list(child.name, level + 1)

	add_to_list(None, 0)

	return filtered_item_group

def sort_item_group(item_group, is_root=False, key="name"):

	def compare_item_groups(a, b):
		return cmp(a[key], b[key]) or 1

	item_group.sort(key = functools.cmp_to_key(compare_item_groups))

def prepare_data(filters,item_group):
	data = []

	for d in item_group:
		# add to output
		row = frappe._dict({
			"item_code": _(d.item_code or ''),
			"item_group": _(d.item_name or d.name),
			"parent_item_group": _(d.parent_item_group),
			"indent": flt(d.indent),
			"net_amount": flt(d.net_amount),
			"tax_amount": flt(d.tax_amount),
			"total_amount": flt(d.total_amount),
			"is_group": d.is_group
		})
		data.append(row)
	return data

def get_columns(filters):
	return [
		{
			"fieldname": "item_group",
			"label": ("Item Group"),
			"fieldtype": "Data",
			"options": "Item Group",
			"width": 350
		},
		{
			"fieldname": "net_amount",
			"label": ("Net Amount"),
			"fieldtype": "Currency",
			"width": 150
		},
		{
			"fieldname": "tax_amount",
			"label": ("Tax Amount"),
			"fieldtype": "Currency",
			"width": 150
		},
		{
			"fieldname": "total_amount",
			"label": "Total Amount",
			"fieldtype": "Currency",
			"width": 150
		},
	]