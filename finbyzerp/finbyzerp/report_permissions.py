import frappe
from frappe import _
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.permissions import get_allowed_docs_for_doctype


def check_company_permission(company, doctype):
	"""Stop a user limited to some companies (User Permission) from running a report on another one.

	The reports read their tables with plain SQL, which does not look at User Permissions.
	Users without a Company limit for `doctype` are not affected."""
	allowed = get_allowed_docs_for_doctype(get_user_permissions().get("Company", []), doctype)
	if not allowed or company in allowed:
		return

	if company:
		message = _("You do not have access to company {0}").format(frappe.bold(frappe.utils.escape_html(str(company))))
	else:
		message = _("Please select a company")
	frappe.throw(message, frappe.PermissionError)
