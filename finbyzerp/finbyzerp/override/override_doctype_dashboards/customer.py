import frappe
from frappe import _


def get_data(data):
	data["heatmap"] = True
	data["heatmap_message"] = _(
		"This is based on transactions against this Customer. See timeline below for details"
	)
	return add_meetings(data)


def add_meetings(data):
	"""Add our meeting doctypes to the standard Connections, keep everything ERPNext shows."""
	meetings = [d for d in ("Meeting Schedule", "Meeting") if frappe.db.exists("DocType", d)]
	if not meetings:
		return data

	fieldnames = data.setdefault("non_standard_fieldnames", {})
	for doctype in meetings:
		fieldnames[doctype] = "party"

	data.setdefault("transactions", []).append({"label": _("Meeting"), "items": meetings})
	return data
