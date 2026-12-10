frappe.ui.form.on("Supplier", {
	setup(frm) {
		// ERPNext lists only contacts already linked to this supplier. A new supplier has none,
		// so a contact made from this field would be rejected. On a new supplier, list all
		// contacts; the server links the chosen one on save.
		frm.set_query("supplier_primary_contact", (doc) => {
			if (doc.__islocal) {
				return {};
			}
			return {
				query: "erpnext.buying.doctype.supplier.supplier.get_supplier_primary",
				filters: { supplier: doc.name, type: "Contact" },
			};
		});
	},
});
