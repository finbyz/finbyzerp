import frappe
from frappe import _

def before_rename(self, method, old, new, merge=False):
	fiscal_year_frozen_till_date = frappe.db.get_value("Accounts Settings", None, "fiscal_year_frozen_till_date")
	if fiscal_year_frozen_till_date and merge:
		frappe.throw(
			_("No one Authorized to Merge Supplier as Fiscal Year Frozen Date has Applied")
			)

def link_primary_contact(self, method=None):
	"""Link a new supplier's Primary Contact to the supplier before ERPNext validates it.

	On a new supplier the contact is made from the Primary Contact field, before the
	supplier exists, so it has no link to it. ERPNext v16 refuses an unlinked primary
	contact, so add the link here (as ERPNext's own make_contact does).
	"""
	if not self.is_new() or not self.supplier_primary_contact:
		return

	contact = frappe.get_doc("Contact", self.supplier_primary_contact)
	if any(l.link_doctype == "Supplier" and l.link_name == self.name for l in contact.links):
		return

	# Insert the link row directly: Contact.save() loads every linked record to set its
	# title, and this supplier is not in the database yet. If the supplier insert fails,
	# the transaction rolls this row back too.
	frappe.get_doc(
		{
			"doctype": "Dynamic Link",
			"parent": contact.name,
			"parenttype": "Contact",
			"parentfield": "links",
			"idx": len(contact.links) + 1,
			"link_doctype": "Supplier",
			"link_name": self.name,
			"link_title": self.supplier_name,
		}
	).db_insert()
