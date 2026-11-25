import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import frappe
from finbyzerp.finbyzerp.doc_events import sales_order, sales_invoice


class TestContactEmailTarget(unittest.TestCase):
    def test_hooks_write_to_their_own_document_type(self):
        for module, doctype in ((sales_order, "Sales Order"), (sales_invoice, "Sales Invoice")):
            for populated in (True, False):
                with self.subTest(doctype=doctype, populated=populated):
                    doc = frappe._dict(
                        name="TEST-DOCUMENT", contact_email="first@example.com" if populated else "",
                        other_contacts=[frappe._dict(email_id="second@example.com")] if populated else [],
                    )
                    write = Mock()
                    with patch.object(module, "frappe", SimpleNamespace(db=SimpleNamespace(set_value=write))):
                        if module is sales_order:
                            module.other_contact_list(doc, "validate")
                        else:
                            module.other_contact_list(doc)
                    expected = "first@example.com, second@example.com" if populated else " "
                    self.assertEqual(doc.email, expected)
                    write.assert_called_once_with(doctype, doc.name, "email", expected)
