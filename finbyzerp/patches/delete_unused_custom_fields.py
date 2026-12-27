import frappe


def execute():
	for name in ("Address-fetch_from_gst_no", "System Settings-create_comments"):
		frappe.delete_doc_if_exists("Custom Field", name)
