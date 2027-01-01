import io
import shlex
import unittest
from unittest.mock import patch

import frappe
from finbyzerp import mcp_upload
from frappe.permissions import add_permission, update_permission_property
from frappe.utils import set_request
from pypdf import PdfWriter

USER = "mcp-upload-test@example.com"
ROLE = "MCP Upload Test"


def small_pdf():
    out, writer = io.BytesIO(), PdfWriter()
    writer.add_blank_page(100, 100)
    writer.write(out)
    return out.getvalue()


PDF = small_pdf()


class TestMCPUpload(unittest.TestCase):
    """Works on a ToDo of a test user. Nothing is committed."""

    def setUp(self):
        self.addCleanup(self.clean_up)
        self.urls = []
        frappe.set_user("Administrator")
        # sites give the rights on File to different roles, so the test brings its own
        frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)
        add_permission("File", ROLE)
        update_permission_property("File", ROLE, 0, "create", 1, validate=False)
        frappe.get_doc(
            {"doctype": "User", "email": USER, "first_name": "Upload Test", "send_welcome_email": 0,
             "roles": [{"role": "Desk User"}, {"role": ROLE}]}
        ).insert(ignore_permissions=True)
        self.mine = self.todo(USER)
        self.other = self.todo("Administrator")
        frappe.set_user(USER)

    def clean_up(self):
        frappe.set_user("Administrator")
        for name in self.urls:
            frappe.delete_doc("File", name, force=True, ignore_permissions=True)
        frappe.db.rollback()
        frappe.clear_cache(doctype="File")  # it may hold the test role
        frappe.local.request = None

    def todo(self, user):
        return frappe.get_doc(
            {"doctype": "ToDo", "description": "upload test", "allocated_to": user, "assigned_by": user}
        ).insert(ignore_permissions=True).name

    def prepare(self, **kwargs):
        args = {"doctype": "ToDo", "docname": self.mine, "file_name": "quote.pdf", **kwargs}
        return mcp_upload.prepare(**args)

    def token(self, **kwargs):
        return self.prepare(**kwargs)["upload_page"].split("#t=")[1]

    def send(self, token, content=PDF, **form):
        """As the request comes in: a guest with a token."""
        frappe.set_user("Guest")
        set_request(
            method="POST", path="/", headers={mcp_upload.TOKEN_HEADER: token},
            data={"file": (io.BytesIO(content), "local name.pdf"), **form},
        )
        frappe.local.request_ip = "127.0.0.1"
        frappe.local.form_dict = frappe._dict(form)
        with patch("frappe.rate_limiter.frappe.cache.incrby", return_value=1):
            answer = mcp_upload.upload()
        self.urls.append(answer["file"])
        return answer

    def test_attaches_as_the_user_who_asked(self):
        answer = self.send(self.token())
        self.assertEqual(frappe.session.user, "Guest")
        doc = frappe.get_doc("File", answer["file"])
        self.assertEqual((doc.attached_to_doctype, doc.attached_to_name), ("ToDo", self.mine))
        self.assertEqual((doc.owner, doc.is_private), (USER, 1))
        self.assertTrue(doc.file_name.startswith("quote"))
        self.assertEqual(doc.get_content(encodings=[]), PDF)

    def test_public_only_when_asked(self):
        self.assertEqual(self.send(self.token(is_private=0))["is_private"], 0)

    def test_page_shows_who_asked_and_where_it_goes(self):
        token = self.token()
        frappe.set_user("Guest")
        set_request(method="POST", path="/", headers={mcp_upload.TOKEN_HEADER: token})
        frappe.local.request_ip = "127.0.0.1"
        with patch("frappe.rate_limiter.frappe.cache.incrby", return_value=1):
            place = mcp_upload.describe()
        self.assertEqual(place["asked_by"], f"Upload Test ({USER})")
        self.assertIn(self.mine, place["record"])
        self.send(token)  # looking does not use it up

    def test_user_without_desk_sends_documents_only(self):
        token, page = self.token(file_name="page.html"), self.token()
        with patch("frappe.core.doctype.user.user.User.has_desk_access", return_value=False):
            self.assertRaises(frappe.ValidationError, self.send, token)
            self.send(page)

    def test_address_takes_one_file(self):
        token = self.token()
        self.send(token)
        self.assertRaises(frappe.PermissionError, self.send, token)

    def test_failed_upload_can_be_tried_again(self):
        token = self.token()
        self.assertRaises(frappe.ValidationError, self.send, token, b"")
        with patch.object(mcp_upload, "_attach", side_effect=frappe.ValidationError):
            self.assertRaises(frappe.ValidationError, self.send, token)
        self.assertEqual(frappe.session.user, "Guest")
        self.send(token)

    def test_two_at_the_same_moment(self):
        token = self.token()
        with mcp_upload._only_once(token):
            self.assertRaises(frappe.PermissionError, self.send, token)

    def test_wrong_token(self):
        for token in ("", "0" * 64):
            self.assertRaises(frappe.PermissionError, self.send, token)

    def test_needs_write_permission(self):
        self.assertRaises(frappe.PermissionError, self.prepare, docname=self.other)
        self.assertRaises(frappe.DoesNotExistError, self.prepare, docname="no such record")

    def test_rights_are_checked_again_at_upload(self):
        token = self.token()
        frappe.db.set_value("ToDo", self.mine, {"allocated_to": "Administrator", "assigned_by": "Administrator",
                                                "owner": "Administrator"})
        self.assertRaises(frappe.PermissionError, self.send, token)

    def test_disabled_user(self):
        token = self.token()
        frappe.db.set_value("User", USER, "enabled", 0)
        self.assertRaises(frappe.PermissionError, self.send, token)

    def test_deleted_record(self):
        token = self.token()
        frappe.db.delete("ToDo", self.mine)
        self.assertRaises(frappe.DoesNotExistError, self.send, token)

    def test_broken_pdf(self):
        self.assertRaises(frappe.ValidationError, self.send, self.token(), b"hello")

    def test_size_limit(self):
        token = self.token()
        with patch.object(mcp_upload, "MAX_BYTES", 10):
            self.assertRaises(frappe.ValidationError, self.send, token)

    def test_form_cannot_change_the_target(self):
        answer = self.send(self.token(), doctype="User", docname="Administrator", is_private="0",
                           method="frappe.ping", file_name="picked.pdf")
        doc = frappe.get_doc("File", answer["file"])
        self.assertEqual((doc.attached_to_name, doc.is_private), (self.mine, 1))
        self.assertTrue(doc.file_name.startswith("picked"))

    def test_number_as_id(self):
        with patch.object(frappe.db, "exists", return_value=True), patch.object(mcp_upload, "check_write_permission"):
            token = self.token(docname=12)
        self.assertEqual(mcp_upload._place(token)["docname"], "12")

    def test_file_name(self):
        for name in ("", "  ", ".env", "a/"):
            self.assertRaises(frappe.ValidationError, self.prepare, file_name=name)
        self.assertTrue(self.send(self.token(file_name="../../x/plan.pdf"))["file_name"].startswith("plan"))

    def test_command_is_one_curl_call(self):
        words = shlex.split(self.prepare()["upload_command"])
        self.assertEqual(words[:4], ["curl", "-sS", "-F", 'file=@"PATH_OF_THE_FILE"'])
        self.assertEqual(len(words), 7)
