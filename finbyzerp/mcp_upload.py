"""Attach a file to a record through Claude (MCP).

An MCP tool call only carries text, so the file does not travel in the call. Claude asks for a one-time
address with `prepare`, the file goes there by itself (`upload`), and lands on the record under the name of
the user who asked. Whoever holds the token can add that one file to that one record, nothing else.
"""

import hashlib
import mimetypes
import os
import secrets
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.core.api.file import get_max_file_size
from frappe.handler import ALLOWED_MIMETYPES, check_write_permission
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, get_url
from pypdf.errors import PyPdfError

MAX_BYTES = 16 * 1024 * 1024
VALID_SECONDS = 10 * 60
TOKEN_HEADER = "X-Upload-Token"


@frappe.whitelist(methods=["POST"])
def prepare(doctype: str, docname: str | int, file_name: str, is_private: int = 1) -> dict:
    """First step to attach a file (PDF, picture, Excel, any document) to an existing record. Nothing is attached yet.

    With a shell, run upload_command with the real path of the file. Copy the file to a plain name first when its
    path holds a quote or another special sign. Without one, or when it cannot reach the
    address, give the user upload_page to open and pick the file there. The answer of the upload holds the
    file_url, which can then be set in an Attach field of the record. One address takes one file.

    :param doctype: DocType of the record, for example Sales Order
    :param docname: name (ID) of the record, it must exist
    :param file_name: name of the file with its ending, for example quote.pdf
    :param is_private: 1 (default): only people who can open the record. 0: anyone with the link, only when the user asks for it
    """
    file_name = os.path.basename(file_name.replace("\\", "/")).strip()
    if not file_name or file_name.startswith("."):
        frappe.throw(_("Give the file name with its ending, for example quote.pdf"))
    docname = str(docname)
    if not frappe.db.exists(doctype, docname):
        frappe.throw(_("{0} {1} does not exist").format(doctype, docname), frappe.DoesNotExistError)
    check_write_permission(doctype, docname)
    frappe.has_permission("File", "create", throw=True)

    token = secrets.token_hex(32)
    place = {
        "user": frappe.session.user,
        "doctype": doctype,
        "docname": docname,
        "file_name": file_name,
        "is_private": cint(is_private),
    }
    frappe.cache.set_value(_key(token), place, expires_in_sec=VALID_SECONDS)

    url = get_url("/api/method/finbyzerp.mcp_upload.upload")
    return {
        "upload_command": f"curl -sS -F 'file=@\"PATH_OF_THE_FILE\"' -H '{TOKEN_HEADER}: {token}' '{url}'",
        # after the #, so that the token never reaches a server log
        "upload_page": get_url("/mcp_upload") + f"#t={token}",
        "valid_minutes": VALID_SECONDS // 60,
        "max_mb": _max_bytes() // (1024 * 1024),
    }


@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
@rate_limit(limit=100, seconds=10 * 60)
def describe() -> dict:
    """What the page shows before a file is picked: an address can be passed on, so the person must see who gets the file."""
    place = _place(_token())
    name = frappe.db.get_value("User", place["user"], "full_name")
    return {
        # people can change their own name, not their login
        "asked_by": f"{name} ({place['user']})" if name else place["user"],
        "record": f"{_(place['doctype'])} {place['docname']}",
        "is_private": place["is_private"],
        "max_mb": _max_bytes() // (1024 * 1024),
    }


# Guest: the token is the permission. It names the user, and their rights are checked again here.
@frappe.whitelist(allow_guest=True, methods=["POST"])  # nosemgrep: guest-whitelisted-method
@rate_limit(limit=100, seconds=10 * 60)
def upload() -> dict:
    """Takes the file for an address given by `prepare`."""
    token = _token()
    place = _place(token)
    file = frappe.request.files.get("file")
    if not file or not file.filename:
        frappe.throw(_("No file was received."))
    content = _read(file)
    # on the page a person picks the file, and it can be another one than Claude named
    file_name = frappe.form_dict.get("file_name") or place["file_name"]

    with _only_once(token), _as_user(place["user"]):
        doc = _attach(place, file_name, content)
        return {
            "file": doc.name,
            "file_name": doc.file_name,
            "file_url": doc.file_url,
            "is_private": doc.is_private,
            "attached_to": f"{place['doctype']} {place['docname']}",
        }


def _attach(place: dict, file_name: str, content: bytes):
    """Same checks as frappe.handler.upload_file. That one buffers in a file named after user and file name, so two
    uploads of the same name at the same moment could swap their content."""
    doctype, docname = place["doctype"], place["docname"]
    # the record may be gone by now
    if not frappe.db.exists(doctype, docname):
        frappe.throw(_("The record does not exist any more."), frappe.DoesNotExistError)
    check_write_permission(doctype, docname)
    user = frappe.get_cached_doc("User", frappe.session.user)
    if not user.has_desk_access() and mimetypes.guess_type(file_name)[0] not in ALLOWED_MIMETYPES:
        frappe.throw(_("You can only upload JPG, PNG, GIF, PDF, TXT, CSV or Microsoft documents."))
    try:
        return frappe.get_doc(
            {
                "doctype": "File",
                "attached_to_doctype": doctype,
                "attached_to_name": docname,
                "folder": "Home",
                "file_name": file_name,
                "is_private": place["is_private"],
                "content": content,
            }
        ).insert()
    except PyPdfError:
        frappe.throw(_("This PDF cannot be read. Check that the file is complete and really a PDF."))


def _token() -> str:
    return frappe.get_request_header(TOKEN_HEADER) or ""


def _place(token: str) -> dict:
    place = frappe.cache.get_value(_key(token), expires=True) if token else None
    if not place:
        frappe.throw(
            _("This upload address is not valid any more. Ask Claude for a new one."), frappe.PermissionError
        )
    return place


def _key(token: str) -> str:
    return "mcp_upload:" + hashlib.sha256(token.encode()).hexdigest()


def _max_bytes() -> int:
    return min(MAX_BYTES, get_max_file_size())


def _read(file) -> bytes:
    size = file.stream.seek(0, os.SEEK_END)
    file.stream.seek(0)
    if not size:
        frappe.throw(_("The file is empty."))
    if size > _max_bytes():
        frappe.throw(_("The file is over {0} MB.").format(_max_bytes() // (1024 * 1024)))
    return file.stream.read()


@contextmanager
def _only_once(token: str):
    """Two uploads at the same moment must not both pass. A failed one may be tried again."""
    # make_key puts the site into the name
    claim = frappe.cache.make_key(_key(token) + ":claim")
    if not frappe.cache.set(claim, 1, ex=VALID_SECONDS, nx=True):  # nosemgrep: frappe-cache-breaks-multitenancy
        frappe.throw(_("A file was uploaded here already. Ask Claude for a new address."), frappe.PermissionError)
    try:
        yield
    except BaseException:
        frappe.cache.delete(claim)
        raise
    frappe.cache.delete_value(_key(token))


@contextmanager
def _as_user(user: str):
    if not frappe.db.get_value("User", user, "enabled"):
        frappe.throw(_("This user is not active."), frappe.PermissionError)
    session = frappe.local.session
    before = (session.user, session.sid, session.data)
    # audited: only the user the token was made for, and the old user is put back in finally
    frappe.set_user(user)  # nosemgrep: frappe-setuser
    try:
        yield
    finally:
        frappe.set_user(before[0])  # nosemgrep: frappe-setuser
        session.sid, session.data = before[1:]
