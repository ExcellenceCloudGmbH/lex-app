"""ui.field(kind="file"): a file dropped into a form, sent in chunks, staged in a workspace area, handed to the handler.

Intent: a tool asks for a statement as a PDF. Written by hand that is an upload handler writing into Reflex's public
upload folder, a list of what arrived, a remove handler, size and type checks, a check of the file's first bytes, a
cleanup when the person leaves, and a submit that finds the file again. Declared as a field, the file goes in chunks
into the person's own working area, never into the public folder; the field lists it with Remove; each problem is a
sentence at the field; the submit hands the handler a ui.StagedFile; a success, a new visit or another person on the
tab leave nothing in the field. A regression writes an upload where anyone can fetch it, hands one person's file to
another, keeps a file the person left behind, or lets a wrong file through.
Cluster 1gb -- scenarios 1.1251-1.1257. Type: U (Reflex's own upload route, driven by ui.testing.Harness.upload).
Covers: lex/lex_app/reflex/ui/uploads.py (declare, receive, remove, taken, sending, sent, forget_visit),
lex/lex_app/reflex/ui/state.py (ui_upload, ui_upload_remove, ui_open, _answers_for), lex/lex_app/reflex/ui/forms.py
(check of a file field, receive, done), lex/lex_app/reflex/ui/pages/forms.py (field kind="file", form workspace=),
lex/lex_app/reflex/ui/workspace.py (StagedFile.stored/open/read, Area.begin, Staging), lex/lex_app/reflex/ui/testing.py
(Harness.upload).
Run: python -m lex pytest lex/test_project/tests/init/test_1gb_ui_file_field.py -v
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import tempfile
import threading
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, private, testing, uploads, workspace
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

STATEMENTS = ui.workspace("statements-1gb")
PDF = b"%PDF-1.7\n" + b"x" * 20_000
RECEIVED: list = []
CHECKING = {"called": threading.Event(), "go": threading.Event(), "wait": False}


def is_pdf(name, head):
    if CHECKING["wait"]:
        CHECKING["called"].set()
        CHECKING["go"].wait(5)
    return None if head.startswith(b"%PDF-") else f"{name} is not a PDF."


class StatementState(ui.State):
    """A tool that takes a statement (lex.ui's own area) and one that keeps receipts (the tool's own area)."""

    sent: str = ""

    @ui.action
    def send(self, values):
        handle = values["statement"]
        if values["month"] == "refuse":
            raise ui.Refuse("Not this month.")
        RECEIVED.append((handle, handle.read()))
        self.sent = f"{handle.name}:{handle.size}"

    @ui.action
    def keep_receipts(self, values):
        RECEIVED.append(list(values["receipts"]))
        self.sent = ",".join(one.name for one in values["receipts"])


def statement_page():
    return ui.form(title="Send a statement", submit=StatementState.send, fields=[
        ui.field("month", required=True),
        ui.field("statement", kind="file", accept=[".pdf"], max_mb=0.05, required=True, check=is_pdf,
                 help="The bank's statement for the month.")])


def receipts_page():
    return ui.form(title="Receipts", submit=StatementState.keep_receipts, workspace=STATEMENTS, fields=[
        ui.field("receipts", kind="file", accept=["PNG", ".jpg"], max_files=2)])


def _build() -> str:
    built = statement_page().build(Build(page="statement", route="/statement"))
    receipts_page().build(Build(page="receipts", route="/receipts"))
    return str(built) + "\n".join(built._get_all_hooks())


def _session(steps, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab1") as harness:
            await harness.open_tab("/statement")
            await (await harness.send(State, "ui_open", page="/statement"))
            return await steps(harness)

    return asyncio.run(scenario())


async def _ui(harness) -> State:
    return await harness._state(State)


def _ident(handler, key) -> str:
    return f"{handler.fn.__ui_fn__.__module__}.{handler.fn.__ui_fn__.__qualname__}|{key}"


def _area(owner="anna", space=uploads.FORMS):
    return workspace.find(space, tab="tab1", owner=owner)


def _on_disk(area) -> list:
    folder = area._folder if area is not None else None
    return sorted(one.name for one in folder.iterdir() if not one.name.startswith(".")) if folder else []


class TestCluster01gb_FileField(SimpleTestCase):
    """Cluster 1gb: the file field."""

    def setUp(self):
        workspace.clear()
        private.clear()
        RECEIVED.clear()
        CHECKING["wait"] = False
        CHECKING["called"].clear()
        CHECKING["go"].clear()
        self.dir = tempfile.TemporaryDirectory()
        self.public = pathlib.Path(self.dir.name) / "reflex-uploads"
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws"),
                                               "REFLEX_UPLOADED_FILES_DIR": str(self.public)})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)
        self.text = _build()

    def test_01_1251_the_field_is_rfds_drop_zone_sending_chunks_with_progress_and_remove(self):
        """
        Scenario 1.1251: a file field is RFDS's drop zone whose drop sends the files in chunks to State.ui_upload
        Given: a form with ui.field("statement", kind="file", accept=[".pdf"], max_mb=0.05)
        When: its page is built
        Then: RFDS's drop zone takes .pdf as application/pdf, 50,000 bytes, one file; its drop starts Reflex's chunked
              upload of State.ui_upload with the field's id and the tab's visit; a progress bar is drawn from the
              upload's progress; the files the server lists for the field each have Remove; the field's message
              is the server's
        """
        ident = _ident(StatementState.send, "statement")
        for needle, why in (('"data-slot":"rfds-upload"', "RFDS's drop zone"),
                            ('["application/pdf"] : [".pdf"]', "the endings it takes, as RFDS takes them"),
                            ('["maxSize"] : 50000', "the size limit"),
                            ('["maxFiles"] : 1', "one file"),
                            ('"uploadFiles"', "Reflex's upload, not an event over the socket"),
                            ('ui_upload", ({ ["files"]', "the chunked upload handler of lex.ui"),
                            ('["upload_param_name"] : "chunks"', "in chunks: the handler takes an UploadChunkIterator"),
                            (f'["field"] : "{ident}"', "the field's id"),
                            ("ui_visit_rx_state_", "the visit it belongs to"),
                            ("on_upload_progress", "the upload's progress is followed"),
                            ('rfdsI18n.t("Uploading", "Uploading"', "a progress bar while it goes"),
                            (f'ui_uploads_rx_state_?.["{ident}"]', "the files the server lists"),
                            ("ui_upload_remove", "each with Remove"),
                            ('ui_invalid_rx_state_?.["StatementState.send|statement"]', "the server's message")):
            with self.subTest(needle=needle):
                self.assertIn(needle, self.text, why)
        self.assertEqual(uploads._FIELDS[ident].space, uploads.FORMS, "lex.ui's own area for forms")
        receipts = uploads._FIELDS[_ident(StatementState.keep_receipts, "receipts")]
        self.assertEqual((receipts.space, receipts.accept, receipts.max_files), ("statements-1gb", (".png", ".jpg"), 2),
                         "the form's workspace=, the endings in lower case with their dot")

    def test_02_1252_a_dropped_file_is_staged_listed_and_handed_to_the_handler(self):
        """
        Scenario 1.1252: the drop reaches the person's area in chunks; the submit hands a ui.StagedFile; a success
        empties the field and, in lex.ui's own area, deletes the file once the handler has finished
        Given: anna's tab on the statement page; Reflex's upload folder set to an empty folder
        When: march.pdf (20 KB) is dropped through Reflex's upload route in 4 KB parts, then the form is sent
        Then: the route takes it (202); the field lists march.pdf with its size and nothing is in Reflex's folder; the
              file is in anna's area of lex.ui's forms workspace under lex.ui's own name; the handler received a
              StagedFile named march.pdf and read its bytes; afterwards the field is empty and the file deleted
        """
        async def steps(h):
            status = await h.upload(StatementState.send, "statement", {"march.pdf": PDF}, chunk=4096)
            listed = dict((await _ui(h)).ui_uploads)
            area = _area()
            stored = _on_disk(area)
            await (await h.send(StatementState, "send", values={"month": "March", "statement": "forged"}))
            return (status, listed, stored, _on_disk(area), dict((await _ui(h)).ui_uploads),     # while the tab is open
                    await h.fields(StatementState))

        status, listed, stored, left, after, fields = _session(steps)
        ident = _ident(StatementState.send, "statement")
        self.assertEqual(status, 202)
        self.assertEqual([(one["name"], one["size"]) for one in listed[ident]], [("march.pdf", "20 KB")])
        self.assertFalse(self.public.exists() and any(self.public.iterdir()), "nothing in Reflex's public folder")
        self.assertEqual(len(stored), 1)
        self.assertTrue(stored[0].startswith(uploads.STORED), "kept under lex.ui's own name, never march.pdf")
        handle, data = RECEIVED[0]
        self.assertIsInstance(handle, ui.StagedFile)
        self.assertEqual((handle.name, handle.size, data), ("march.pdf", len(PDF), PDF))
        self.assertEqual(fields["sent"], f"march.pdf:{len(PDF)}", "the browser's value for the field is never used")
        self.assertNotIn(ident, after, "a success empties the field")
        self.assertEqual(left, [], "lex.ui's own area deletes what the handler received")

    def test_03_1253_each_problem_is_a_sentence_at_the_field_and_leaves_nothing(self):
        """
        Scenario 1.1253: a wrong ending, a file too large, an empty one, one the check refuses, one too many
        When: each is dropped on its own
        Then: each says why at the field; the area holds no file and the field lists none; a later good drop clears
              the message
        """
        cases = [({"march.docx": PDF}, "march.docx is not a file this field takes: .pdf."),
                 ({"big.pdf": b"%PDF-" + b"x" * 60_000}, "big.pdf is larger than 0.05 MB."),
                 ({"empty.pdf": b""}, "empty.pdf is empty."),
                 ({"fake.pdf": b"<html>" + b"x" * 9000}, "fake.pdf is not a PDF."),
                 ({"small.pdf": b"<html>"}, "small.pdf is not a PDF."),
                 ([("a.pdf", PDF), ("b.pdf", PDF)], "Choose one file.")]

        async def steps(h):
            said = []
            for files, _ in cases:
                await h.upload(StatementState.send, "statement", files, chunk=4096)
                state = await _ui(h)
                said.append((dict(state.ui_invalid).get("StatementState.send|statement"),
                             dict(state.ui_uploads), _on_disk(_area())))
            await h.upload(StatementState.send, "statement", {"march.pdf": PDF})
            return said, dict((await _ui(h)).ui_invalid)

        said, last = _session(steps)
        for (files, message), (got, listed, stored) in zip(cases, said):
            with self.subTest(message=message):
                self.assertEqual(got, message)
                self.assertEqual(listed, {}, "nothing listed")
                self.assertEqual(stored, [], "nothing left in the area")
        self.assertNotIn("StatementState.send|statement", last, "a good drop clears the message")

    def test_04_1254_remove_a_refusal_keeps_the_file_a_missing_file_is_refused(self):
        """
        Scenario 1.1254: Remove deletes now; a refused submit leaves the file in the field; required without a file
        When: the form is sent without a file; a file is dropped and the handler refuses; then Remove is pressed
        Then: "Choose a file." at the field and the handler never ran; after the refusal the file is still listed
              and on disk; after Remove it is neither
        """
        ident = _ident(StatementState.send, "statement")

        async def steps(h):
            await (await h.send(StatementState, "send", values={"month": "March"}))
            missing = dict((await _ui(h)).ui_invalid)
            await h.upload(StatementState.send, "statement", {"march.pdf": PDF})
            await (await h.send(StatementState, "send", values={"month": "refuse"}))
            kept = dict((await _ui(h)).ui_uploads)[ident]
            on_disk = _on_disk(_area())
            await (await h.send(State, "ui_upload_remove", field=ident, file=kept[0]["id"]))
            return missing, kept, on_disk, dict((await _ui(h)).ui_uploads), _on_disk(_area())

        missing, kept, on_disk, after, left = _session(steps)
        self.assertEqual(missing.get("StatementState.send|statement"), "Choose a file.")
        self.assertEqual(RECEIVED, [], "the handler ran with a file only, and refused that one")
        self.assertEqual([one["name"] for one in kept], ["march.pdf"], "a refusal leaves the file in the field")
        self.assertEqual(len(on_disk), 1)
        self.assertEqual((after, left), ({}, []), "Remove deletes it now")

    def test_05_1255_a_new_visit_a_gone_visit_and_another_person_leave_nothing(self):
        """
        Scenario 1.1255: an upload belongs to its visit and its person
        When: a file is dropped and the page is opened again; a drop is sent for an earlier visit; a drop is still
              being checked when the page is opened again; anna drops a file and bob signs in on the tab
        Then: the new visit empties the field and deletes the file; the drop for an earlier visit stages nothing;
              the drop that ends after the new visit leaves nothing; bob sees no file listed and his submit gets none
        """
        async def steps(h):
            out = {}
            await h.upload(StatementState.send, "statement", {"march.pdf": PDF})
            await (await h.send(State, "ui_open", page="/statement"))
            out["new visit"] = (dict((await _ui(h)).ui_uploads), _on_disk(_area()))
            visit = int((await _ui(h)).ui_visit)
            await h.upload(StatementState.send, "statement", {"march.pdf": PDF}, visit=visit - 1)
            out["gone visit"] = (dict((await _ui(h)).ui_uploads), _on_disk(_area()))
            CHECKING["wait"] = True
            sending = asyncio.ensure_future(h.upload(StatementState.send, "statement", {"march.pdf": PDF}))
            for _ in range(500):
                if CHECKING["called"].is_set() or sending.done():
                    break
                await asyncio.sleep(0.01)
            self.assertTrue(CHECKING["called"].is_set(), "the check runs while the upload is open")
            await (await h.send(State, "ui_open", page="/statement"))
            CHECKING["go"].set()
            await sending
            CHECKING["wait"] = False
            out["left meanwhile"] = (dict((await _ui(h)).ui_uploads), _on_disk(_area()))
            await h.upload(StatementState.send, "statement", {"march.pdf": PDF})
            previous = context.set_user_id_of(lambda state: "bob")
            try:
                await (await h.send(State, "ui_open", page="/statement"))
                shown = dict((await _ui(h)).ui_uploads)
                await (await h.send(StatementState, "send", values={"month": "March"}))
                out["bob"] = (shown, dict((await _ui(h)).ui_invalid).get("StatementState.send|statement"))
            finally:
                context.set_user_id_of(previous)
            return out

        out = _session(steps)
        self.assertEqual(out["new visit"], ({}, []))
        self.assertEqual(out["gone visit"], ({}, []))
        self.assertEqual(out["left meanwhile"], ({}, []))
        self.assertEqual(out["bob"], ({}, "Choose a file."), "anna's file is neither shown to bob nor sent as his")
        self.assertEqual(RECEIVED, [])

    def test_06_1256_several_files_and_the_forms_own_workspace(self):
        """
        Scenario 1.1256: max_files=2 takes two drops and refuses a third; workspace= keeps them after the handler
        Given: the receipts form, workspace=STATEMENTS, accept PNG and JPG, two files at most
        When: a.png is dropped, then b.jpg, then c.png; the form is sent
        Then: the field lists a.png and b.jpg, c.png is refused ("Choose at most 2 files."); the handler gets both
              as a list; after it they are still in the tool's own area, the field empty
        """
        async def steps(h):
            await h.navigate("/receipts")
            await (await h.send(State, "ui_open", page="/receipts"))      # a drop is taken on its form's page
            for name in ("a.png", "b.jpg", "c.png"):
                await h.upload(StatementState.keep_receipts, "receipts", {name: b"\x89PNG" + b"y" * 100})
            ident = _ident(StatementState.keep_receipts, "receipts")
            state = await _ui(h)
            listed = [one["name"] for one in dict(state.ui_uploads)[ident]]
            said = dict(state.ui_invalid).get("StatementState.keep_receipts|receipts")
            await (await h.send(StatementState, "keep_receipts", values={}))
            area = _area(space="statements-1gb")
            return listed, said, dict((await _ui(h)).ui_uploads), sorted(one.name for one in area.files)

        listed, said, after, kept = _session(steps)
        self.assertEqual(listed, ["a.png", "b.jpg"])
        self.assertEqual(said, "Choose at most 2 files.")
        self.assertEqual([one.name for one in RECEIVED[0]], ["a.png", "b.jpg"])
        self.assertEqual(after, {})
        self.assertEqual(kept, ["a.png", "b.jpg"], "the form's workspace keeps them: the tool removes them itself")

    def test_07_1257_a_file_field_declared_wrongly_is_refused(self):
        """
        Scenario 1.1257: what a file field cannot be is refused, saying what to write
        When: a file field without accept=, with options= or value=; accept= on a text field; a check that takes one
              argument; max_files=0; a form with workspace= that is not a ui.workspace
        Then: each is refused (PageError at the build, TypeError where it is written), naming the field
        """
        def page(*fields):
            return ui.form(title="Wrong", submit=StatementState.send, fields=list(fields)).build(Build(page="wrong"))

        for one, needle in ((ui.field("statement", kind="file"), "does not say which"),
                            (ui.field("statement", kind="file", accept=[".pdf"], options=["a"]), "has `options=`"),
                            (ui.field("statement", kind="file", accept=[".pdf"], value="x"), "has `value=`"),
                            (ui.field("statement", accept=[".pdf"]), "go with a file field")):
            with self.subTest(needle=needle), self.assertRaises(PageError) as caught:
                page(ui.field("month"), one)
            self.assertIn(needle, str(caught.exception))
        for call in (lambda: ui.field("statement", kind="file", accept=[".pdf"], check=lambda name: None),
                     lambda: ui.field("statement", kind="file", accept=[".pdf"], max_files=0),
                     lambda: ui.field("statement", kind="file", accept="application/pdf"),
                     lambda: ui.form(title="X", submit=StatementState.send, fields=[], workspace="statements")):
            with self.subTest(call=call), self.assertRaises(TypeError):
                call()
