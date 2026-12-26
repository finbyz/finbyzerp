import frappe


def execute():
	"""ERPNext v16 has its own currency field in this table, so the custom one is a duplicate.

	Only the Custom Field record is removed, the column and its data stay.
	"""
	frappe.delete_doc_if_exists("Custom Field", "Opening Invoice Creation Tool Item-currency", force=1)
