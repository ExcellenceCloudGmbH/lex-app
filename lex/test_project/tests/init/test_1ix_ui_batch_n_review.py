"""lex.ui batch N, review round 1: what the review of batch N found, each pinned by the path a caller takes.

Intent: a draft must belong to one address -- answered on every ask, so a form drawn at another record of the same
route never shows the last one's input -- and a keep that left after a send, or at another address, must be ignored.
"Save and continue" must never hang or leave the page swallowing clicks. A raw ``ui.hold`` must belong to the page
it was taken on, be given back only by its own ticket, end when that page is left, and work around a background
handler's work. ``ui.Refuse(fields=)`` must mark fields from a job, a dialog's submit and a side button, and nothing
but a ``ui.Refuse`` may mark a field. A tab keeps ten drafts, each with its own time, and none after sign-out; a
following file limit stops at its ceiling; a check refusing a file mid-drop keeps the earlier ones; a check cut off
leaves no file; a dialog row's button opens only its own dialog; an e-mail address holds no invisible characters; a
tool's list items are ``- `` lines only; drafts skip ``draft=False`` fields and read the form as its submit does.

Data in these tests is invented (notes, records, minutes, sheets, people). Cluster 1ix -- scenarios 1.2068-1.2085.
Type: U (Reflex's own event processor through ui.testing; node runs lex_forms.jsx's pure decisions).
Covers: lex/lex_app/reflex/ui/drafts.py, lex/lex_app/reflex/ui/state.py (ui_draft_keep, ui_draft_ask, ui_open),
lex/lex_app/reflex/_js/lex_forms.jsx, lex/lex_app/reflex/ui/handlers.py (ui.hold, raw_holds_left, Refuse fields),
lex/lex_app/reflex/ui/forms.py (mark_fields, e-mail), lex/lex_app/reflex/ui/uploads.py (too_large, bytes_within,
finish_file), lex/lex_app/reflex/ui/picks.py (Held.where), lex/lex_app/reflex/ui/pages/forms.py, pages/vocab.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1ix_ui_batch_n_review.py -v
"""

from __future__ import annotations

import asyncio
import json
import time
from unittest import mock

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import drafts, results, uploads, workspace
from lex.lex_app.reflex.ui.pages import vocab
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1ix_ui_batch_n import (DESK, GO, PEOPLE, SAVED, SEEN, SETUP, TICKETS, IxDesk,
                                                              IxNote, IxSteps, _ident, _node, _session, _text,
                                                              _toasts, no_twice, note_form, pure_js)

pytestmark = pytest.mark.init

KEY = "IxNote.file_note"
TYPED = {"title": "Budget review", "points.0.what": "Costs"}


def _answers(tab) -> list:
    """Every answer of a draft ask the tab got, as its script text."""
    return [json.dumps(one.payload) for one in tab.events if "call_script" in one.name
            and "lexDraftFill" in json.dumps(one.payload)]


async def _until(test, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not test() and time.monotonic() < deadline:
        await asyncio.sleep(0.02)


class TestCluster01ix_DraftAddress(SimpleTestCase):
    """1.2068-1.2069: a draft belongs to one address; a late keep is ignored."""

    def setUp(self) -> None:
        SAVED.clear()
        note_form(draft=True).build(Build(page="t1ix_rec", route="/t1ix/rec/[key]"))

    def test_1_2068_every_ask_is_answered_and_a_draft_stays_at_its_address(self) -> None:
        """
        Scenario 1.2068: State.ui_draft_ask between two records of one dynamic route (in-app navigation)
        Given: a note typed at /t1ix/rec/1
        When:  the form asks there; the person moves in the app to /t1ix/rec/2 and the form asks again; node draws a
               field from the browser's slots at each address
        Then:  both asks are answered -- the first with the draft and its address, the second with null and its
               address; a draft held for /t1ix/rec/1 is not read at /t1ix/rec/2; an answer of null empties the slot,
               and a draft arriving after the person typed does not fill it
        """
        async def steps(h):
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0, path="/t1ix/rec/1")).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/t1ix/rec/1")).wait_all()
            await h.navigate("/t1ix/rec/2")
            await (await h.send(State, "ui_open", page="/t1ix/rec/[key]")).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/t1ix/rec/2")).wait_all()
            return _answers(h)

        first, second = _session(steps, "/t1ix/rec/1")
        self.assertIn("Budget review", first)
        self.assertIn("/t1ix/rec/1", first)
        self.assertIn(", null, ", second)
        self.assertIn("/t1ix/rec/2", second)
        title = drafts.started("ix-note", "title", "", "text")
        drawn = _node(f"const draft = {{'ix-note|/t1ix/rec/1': {{title: 'Budget review'}}}};"
                      f"const at = (path) => {{ const window = {{location: {{pathname: path}}, __lexDraft: draft}};"
                      f" return {str(title)}; }};"
                      "console.log(JSON.stringify([at('/t1ix/rec/1'), at('/t1ix/rec/2')]));")
        self.assertEqual(json.loads(drawn), ["Budget review", ""])
        decided = _node(pure_js() + "console.log(JSON.stringify([lexDraftSlot('f', '/a'), lexDraftAnswer(null, false), "
                        "lexDraftAnswer({t: 1}, false), lexDraftAnswer({t: 1}, true)]));")
        self.assertEqual(json.loads(decided), ["f|/a", {"fill": False, "clear": True}, {"fill": True, "clear": False},
                                               {"fill": False, "clear": False}])

    def test_1_2069_a_keep_after_a_send_or_from_another_address_is_ignored(self) -> None:
        """
        Scenario 1.2069: State.ui_draft_keep(form, values, sent, path)
        Given: the note form at /t1ix/rec/1
        When:  a keep is sent; the form is sent with success; a keep taken before that send arrives late; a keep
               taken at /t1ix/rec/9 arrives; a keep taken after the send at this address arrives
        Then:  the late keep and the other address's are ignored (the ask answers null); the last is kept; the
               browser's keeper stops its timer on submit
        """
        async def steps(h):
            ask = lambda: h.send(State, "ui_draft_ask", form=KEY, path="/t1ix/rec/1")  # noqa: E731
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0, path="/t1ix/rec/1")).wait_all()
            await (await h.send(IxNote, "file_note", values=TYPED)).wait_all()
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0, path="/t1ix/rec/1")).wait_all()
            await (await ask()).wait_all()
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=1, path="/t1ix/rec/9")).wait_all()
            await (await ask()).wait_all()
            await (await h.send(State, "ui_draft_keep", form=KEY, values={**TYPED, "title": "Second"}, sent=1,
                                path="/t1ix/rec/1")).wait_all()
            await (await ask()).wait_all()
            return _answers(h)

        late, other, kept = _session(steps, "/t1ix/rec/1")
        self.assertIn(", null, ", late, "a keep that left before the send is ignored")
        self.assertIn(", null, ", other, "a keep of another address is ignored")
        self.assertIn("Second", kept)
        self.assertEqual(SAVED, ["Budget review"])
        from lex.test_project.tests.init.test_1ix_ui_batch_n import FORMS_JS

        self.assertIn('addEventListener("submit", stop, true)', FORMS_JS.read_text())


class TestCluster01ix_SaveAndContinue(SimpleTestCase):
    """1.2070: the Save-and-continue machine never hangs."""

    def test_1_2070_save_and_continue_leaves_on_a_send_and_otherwise_lets_go(self) -> None:
        """
        Scenario 1.2070: lexSaveStep, the guard's steps (node)
        Given: a save out with sent 1 and an answer 'a', for /next
        When:  the server answers the same answer (a problem seen before, a press refused as busy); time passes;
               the person types; a new move is blocked; the server says sent
        Then:  the same answer waits only until LEX_SAVE_WAIT, then lets go; typing and a new block let go at once;
               sent leaves for /next; nothing is pending without a save; the component resets the blocker as it
               saves (no click is swallowed while the dialog is hidden)
        """
        said = _node(pure_js() + "const save = lexSaveStep(null, {type: 'save', sent: 1, answer: 'a', now: 0, "
                     "to: '/next'}).pending; const at = (e) => lexSaveStep(save, e);"
                     "console.log(JSON.stringify([at({type: 'update', sent: 1, answer: 'a', now: 1000}), "
                     "at({type: 'update', sent: 1, answer: 'a', now: LEX_SAVE_WAIT}), at({type: 'input'}), "
                     "at({type: 'blocked'}), at({type: 'update', sent: 2, answer: 'a', now: 5}), "
                     "lexSaveStep(null, {type: 'update', sent: 9, answer: 'z', now: 1})]));")
        waits, gives_up, typed, blocked, sent, idle = json.loads(said)
        self.assertEqual(waits["pending"]["to"], "/next")
        for one in (gives_up, typed, blocked, idle):
            self.assertEqual(one, {"pending": None, "go": None, "submit": False})
        self.assertEqual(sent, {"pending": None, "go": "/next", "submit": False})
        from lex.test_project.tests.init.test_1ix_ui_batch_n import FORMS_JS

        source = FORMS_JS.read_text()
        save = source.split("const save = (e) =>")[1].split("};")[0]
        self.assertIn("blocker.reset()", save, "the blocker lets go as Save is pressed")
        self.assertNotIn("requestSubmit", save, "the send is the step machine's (now, or after an earlier send)")
        self.assertIn("LEX_SAVE_WAIT + 50", source, "a real timer gives up")


class TestCluster01ix_HoldTickets(SimpleTestCase):
    """1.2071-1.2072: a raw hold's ticket, its page, and a background handler."""

    def setUp(self) -> None:
        SEEN.clear()
        GO.clear()
        TICKETS.clear()

    def test_1_2071_a_hold_is_freed_by_its_own_ticket_only(self) -> None:
        """
        Scenario 1.2071: ui.hold.take returns a ticket; release(state, ticket)
        Given: the desk page, half raw and half lex.ui
        When:  the raw side takes the hold; releases with a ticket that is not its own; Approve is pressed; releases
               with its own; Approve is pressed
        Then:  a stranger's ticket frees nothing (refused); its own frees it (Approve ran); release takes a ticket
               and nothing else
        """
        async def steps(h):
            await (await h.send(IxDesk, "raw_take")).wait_all()
            await (await h.send(IxDesk, "raw_release_other")).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            refused = _toasts(h)
            await (await h.send(IxDesk, "raw_release")).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            return refused

        refused = _session(steps, DESK)
        self.assertEqual([one for one in SEEN if isinstance(one, tuple)], [("take", True)])
        self.assertEqual(SEEN.count("approve"), 1)
        self.assertTrue(any("Saving the plan is running" in one for one in refused))

        async def wrong(h):
            with self.assertRaises(TypeError):
                await ui.hold.release(await h._state(State), "not a ticket")

        _session(wrong, DESK)

    def test_1_2072_async_with_holds_the_page_around_a_background_handlers_work(self) -> None:
        """
        Scenario 1.2072: async with ui.hold(self, words) as ticket in @ui.custom(background=True)
        Given: a raw background handler saving a plan outside the tab's lock
        When:  it runs and waits; Approve is pressed; it finishes; Approve is pressed
        Then:  it got a ticket; Approve is refused in its words while it works and runs once it gave the hold back
        """
        async def steps(h):
            running = await h.send(IxDesk, "raw_save")
            await _until(lambda: ("saving", True) in SEEN)
            await (await h.send(IxDesk, "approve")).wait_all()
            refused = _toasts(h)
            GO.set()
            await running.wait_all()
            await _until(lambda: "saved" in SEEN)
            await (await h.send(IxDesk, "approve")).wait_all()
            return refused

        refused = _session(steps, DESK)
        self.assertIn(("saving", True), SEEN)
        self.assertTrue(any("Saving the plan is running" in one for one in refused))
        self.assertEqual(SEEN.count("approve"), 1)


class IxMarks(ui.State):
    """A list of guests, refused at its fields by a job, a dialog and a side button."""

    @ui.job
    def import_guests(self, values):
        raise ui.Refuse("", fields={"source": "That list is not reachable."})
        yield  # noqa: B901 - a job

    @ui.action
    def rename(self, values):
        raise ui.Refuse("", fields={"name": "That name is taken."})

    @ui.action
    def add_guest(self, values):
        SAVED.append(values["guest"])

    @ui.action
    def check_guest(self, values):
        raise ui.Refuse("", fields={"guest": "Already on the list."})

    @ui.action
    def broken(self, values):
        error = ValueError("internal")
        error.fields = {"guest": "SECRET-DETAIL"}
        raise error

    @ui.action
    def broken_list(self, values):
        error = ValueError("internal")
        error.fields = ["guest"]
        raise error


RENAME = ui.dialog("Rename", fields=[ui.field("name", required=True)], submit=IxMarks.rename)


class TestCluster01ix_RefusalPaths(SimpleTestCase):
    """1.2073-1.2076: ui.Refuse(fields=) from a job, a dialog's submit and a side button; nothing else marks."""

    def _invalid(self, steps, route):
        async def run(h):
            await steps(h)
            return dict((await h.fields(State))["ui_invalid"]), _toasts(h)

        return _session(run, route)

    def test_1_2073_a_jobs_refusal_marks_its_field(self) -> None:
        """
        Scenario 1.2073: a @ui.job submit raising ui.Refuse("", fields={"source": ...})
        Given: an import job whose source cannot be reached
        When:  the form is sent
        Then:  the source field carries the job's words
        """
        ui.form(title="Import", submit=IxMarks.import_guests, fields=[ui.field("source")]).build(
            Build(page="t1ix_import", route="/t1ix/import"))
        invalid, _ = self._invalid(lambda h: _sent(h, "import_guests", {"source": "x"}), "/t1ix/import")
        self.assertEqual(invalid.get("IxMarks.import_guests|source"), "That list is not reachable.")

    def test_1_2074_a_dialogs_submit_refusal_marks_its_field(self) -> None:
        """
        Scenario 1.2074: a ui.dialog's submit raising ui.Refuse("", fields={"name": ...})
        Given: a rename dialog
        When:  it is opened and sent
        Then:  its name field carries the words
        """
        text = _text(ui.record(title="Guests", sections=[ui.section("Guests", ui.button("Rename", opens=RENAME))])
                     .build(Build(page="t1ix_rename", route="/t1ix/rename")))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"name": "Ada"})).wait_all()

        invalid, _ = self._invalid(steps, "/t1ix/rename")
        self.assertEqual(invalid.get("IxMarks.rename|name"), "That name is taken.")

    def test_1_2075_a_side_buttons_refusal_marks_the_forms_field(self) -> None:
        """
        Scenario 1.2075: a button beside the submit raising ui.Refuse("", fields={"guest": ...})
        Given: a guest form with a "Check" button
        When:  Check is pressed
        Then:  the guest field carries the words, under the submit's key
        """
        ui.form(title="Guest", submit=IxMarks.add_guest, fields=[ui.field("guest")],
                buttons=[ui.button("Check", IxMarks.check_guest)]).build(Build(page="t1ix_guest", route="/t1ix/guest"))
        invalid, _ = self._invalid(lambda h: _sent(h, "check_guest", {"guest": "Ada"}), "/t1ix/guest")
        self.assertEqual(invalid.get("IxMarks.add_guest|guest"), "Already on the list.")

    def test_1_2076_only_a_ui_refuse_marks_a_field(self) -> None:
        """
        Scenario 1.2076: an ordinary exception carrying a fields attribute (a dict, a list)
        Given: two handlers failing with a ValueError that carries fields=
        When:  each is sent
        Then:  nothing is marked (the failure is a toast with a reference) and a list breaks nothing
        """
        for name in ("broken", "broken_list"):
            ui.form(title=name, submit=getattr(IxMarks, name), fields=[ui.field("guest")]).build(
                Build(page=f"t1ix_{name}", route=f"/t1ix/{name}"))
            invalid, toasts = self._invalid(lambda h, name=name: _sent(h, name, {"guest": "Ada"}), f"/t1ix/{name}")
            self.assertFalse([one for one in invalid if one.startswith(f"IxMarks.{name}|")], name)
            self.assertNotIn("SECRET-DETAIL", json.dumps(invalid))
            self.assertTrue(toasts, f"{name}: the failure is told")


async def _sent(h, handler, values):
    await (await h.send(IxMarks, handler, values=values)).wait_all()


class TestCluster01ix_DraftBounds(SimpleTestCase):
    """1.2077: ten drafts a tab, each with its own time, none after sign-out."""

    def test_1_2077_a_tab_keeps_ten_drafts_each_for_its_own_time_and_none_after_sign_out(self) -> None:
        """
        Scenario 1.2077: drafts at eleven addresses; an hour later; sign-out (LexUser.sign_out)
        Given: the note form on a record route
        When:  drafts are kept at /t1ix/rec/0 .. /t1ix/rec/10; one is asked an hour later; the person signs out
        Then:  the oldest (rec/0) is gone and rec/10 is kept; a draft untouched for an hour is gone while a newer
               one stays; after sign-out nothing is handed over
        """
        note_form(draft=True).build(Build(page="t1ix_rec", route="/t1ix/rec/[key]"))

        async def at(h, n, ask=False):
            await h.navigate(f"/t1ix/rec/{n}")
            await (await h.send(State, "ui_open", page="/t1ix/rec/[key]")).wait_all()
            name = "ui_draft_ask" if ask else "ui_draft_keep"
            extra = {} if ask else {"values": TYPED, "sent": 0}
            await (await h.send(State, name, form=KEY, path=f"/t1ix/rec/{n}", **extra)).wait_all()
            return _answers(h)[-1] if ask else None

        async def steps(h):
            for n in range(11):
                await at(h, n)
            oldest, newest = await at(h, 0, ask=True), await at(h, 10, ask=True)
            now = time.time()
            with mock.patch.object(drafts, "_now", return_value=now + 3500):
                await at(h, 9)                        # kept again: fresh
            with mock.patch.object(drafts, "_now", return_value=now + 3700):
                idle, fresh = await at(h, 8, ask=True), await at(h, 9, ask=True)
            from lex.lex_app.reflex.auth import LexUser

            try:
                await (await h.send(LexUser, "sign_out")).wait_all()
            except Exception:  # noqa: BLE001 - the sign-out's navigation needs a real sign-in; its forget ran first
                pass
            gone = await at(h, 9, ask=True)
            return oldest, newest, idle, fresh, gone

        oldest, newest, idle, fresh, gone = _session(steps, "/t1ix/rec/0")
        self.assertIn(", null, ", oldest)
        self.assertIn("Budget review", newest)
        self.assertIn(", null, ", idle, "an hour without use: gone")
        self.assertIn("Budget review", fresh)
        self.assertIn(", null, ", gone, "signed out: gone")


class IxMinutes(ui.State):
    """Minutes up to a limit a value of the server sets, below the app's own ceiling."""

    limit_mb: float = 100.0

    @ui.action
    def file_minutes(self, values):
        SAVED.append([one.name for one in values["minutes"]])

    @ui.action
    def file_sheets(self, values):
        SAVED.append([one.name for one in values["sheets"]])

    @ui.action
    def file_cut(self, values):
        SAVED.append([one.name for one in values["minutes"]])


class TestCluster01ix_FileBounds(SimpleTestCase):
    """1.2078-1.2080: a following limit's ceiling; a refusal mid-drop; a check cut off."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()

    def test_1_2078_a_following_limit_stops_at_its_ceiling(self) -> None:
        """
        Scenario 1.2078: ui.field(kind="file", max_mb=(IxMinutes.limit_mb, 0.002))
        Given: a state value of 100 MB under a ceiling of 0.002 MB; then infinity; then 0
        When:  a 3 KB file is dropped each time; a ceiling that is no number is declared
        Then:  the ceiling rules (refused "larger than 0.002 MB"); infinity and 0 take no file ("No file can be added
               now."), never a crash; the default ceiling is 200 MB; a bad ceiling is refused when declared
        """
        ui.form(title="Minutes", submit=IxMinutes.file_minutes, fields=[
            ui.field("minutes", kind="file", accept=[".txt"], max_files=2, max_mb=(IxMinutes.limit_mb, 0.002))]).build(
            Build(page="t1ix_ceiling", route="/t1ix/ceiling"))

        async def steps(h):
            said = []
            for value in (100.0, float("inf"), 0.0):
                await h.set_fields(IxMinutes, limit_mb=value)
                await h.upload(IxMinutes.file_minutes, "minutes", {"m.txt": b"x" * 3000})
                said.append(dict((await h.fields(State))["ui_invalid"]).get("IxMinutes.file_minutes|minutes", ""))
            return said

        said = _session(steps, "/t1ix/ceiling")
        self.assertIn("larger than 0.002 MB", said[0])
        self.assertEqual(said[1:], ["No file can be added now.", "No file can be added now."])
        self.assertEqual(uploads.bytes_within(10_000, uploads.FOLLOWING_MB * 1_000_000), 200_000_000)
        with self.assertRaises(TypeError):
            ui.field("minutes", kind="file", accept=[".txt"], max_mb=(IxMinutes.limit_mb, "lots"))

    def test_1_2079_a_check_refusing_a_file_mid_drop_keeps_the_earlier_ones(self) -> None:
        """
        Scenario 1.2079: one_by_one=True with check_file=no_twice
        Given: sheets, one by one, refusing a duplicate by content
        When:  a.txt, b.txt (a.txt's content) and c.txt are dropped at once; the form is sent
        Then:  a.txt is the field's; b.txt is refused in the check's words; c.txt, after it, is not taken
        """
        ui.form(title="Sheets", submit=IxMinutes.file_sheets, fields=[
            ui.field("sheets", kind="file", accept=[".txt"], max_files=5, one_by_one=True, check_file=no_twice)]).build(
            Build(page="t1ix_sheets2", route="/t1ix/sheets2"))

        async def steps(h):
            await h.upload(IxMinutes.file_sheets, "sheets", [("a.txt", b"one"), ("b.txt", b"one"), ("c.txt", b"two")])
            said = dict((await h.fields(State))["ui_invalid"]).get("IxMinutes.file_sheets|sheets", "")
            await (await h.send(IxMinutes, "file_sheets", values={})).wait_all()
            return said

        self.assertEqual(_session(steps, "/t1ix/sheets2"), "Already added.")
        self.assertEqual(SAVED, [["a.txt"]])

    def test_1_2080_a_check_cut_off_leaves_no_file(self) -> None:
        """
        Scenario 1.2080: check_file cancelled while it runs (the browser went)
        Given: a check that is cancelled
        When:  a file is dropped
        Then:  nothing of it stays in the field's area
        """
        def cut(file, held):
            raise asyncio.CancelledError()

        ui.form(title="Cut", submit=IxMinutes.file_cut, fields=[
            ui.field("minutes", kind="file", accept=[".txt"], max_files=2, check_file=cut)]).build(
            Build(page="t1ix_cut", route="/t1ix/cut"))

        async def steps(h):
            try:
                await h.upload(IxMinutes.file_cut, "minutes", {"m.txt": b"x" * 10})
            except BaseException:  # noqa: BLE001 - the upload's task was cancelled, as the browser's going does
                pass
            with workspace._LOCK:
                return [key for area in workspace._AREAS.values() for key in area._files
                        if key.startswith(uploads.STORED)]

        self.assertEqual(_session(steps, "/t1ix/cut"), [])


class TestCluster01ix_Hardening(SimpleTestCase):
    """1.2081-1.2085: dialog rows, e-mail, list markers, what a draft reads, small declarations."""

    def test_1_2081_a_dialog_rows_button_opens_only_its_own_dialog(self) -> None:
        """
        Scenario 1.2081: State.ui_dialog for a row of ui.field_rows(opens=) that is no dialog row
        Given: participants (a dialog row) and a venue (a text row)
        When:  the dialog is opened for "venue"; then for "people"
        Then:  the text row opens nothing; the dialog row opens it
        """
        text = _text(ui.form(title="Set up", submit=IxSteps.save_steps,
                             fields=[ui.field_rows("steps", IxSteps.steps, opens=PEOPLE)]).build(
            Build(page="t1ix_setup", route=SETUP)))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["venue"])).wait_all()
            venue = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog", dialog=ident, args=["people"])).wait_all()
            return venue, (await h.fields(State))["ui_asking"]

        venue, people = _session(steps, SETUP)
        self.assertEqual(venue, "")
        self.assertEqual(people, ident)

    def test_1_2082_an_email_address_holds_no_invisible_characters(self) -> None:
        """
        Scenario 1.2082: kind="email" with a NUL, a zero-width space and a direction mark
        Given: the invitation form
        When:  those addresses are sent
        Then:  each is marked; a plain one is taken
        """
        from lex.test_project.tests.init.test_1ix_ui_batch_n import IxInvite

        ui.form(title="Invite", submit=IxInvite.invite_form,
                fields=[ui.field("email", kind="email", required=True)]).build(Build(page="t1ix_email",
                                                                                     route="/t1ix/email"))
        SAVED.clear()

        async def steps(h):
            said = []
            for sent in ("a\x00b@example.org", "a​@example.org", "ada@exa‎mple.org", "ada@example.org"):
                await (await h.send(IxInvite, "invite_form", values={"email": sent})).wait_all()
                said.append(dict((await h.fields(State))["ui_invalid"]).get("IxInvite.invite_form|email", ""))
            return said

        said = _session(steps, "/t1ix/email")
        self.assertTrue(all(said[:3]))
        self.assertEqual(said[3], "")
        self.assertEqual(SAVED, ["ada@example.org"])

    def test_1_2083_only_dash_lines_are_a_list(self) -> None:
        """
        Scenario 1.2083: ui.messages(marked=True) with "* " and indented "- " lines
        Given: a line of a star item, an indented dash item and a dash item
        When:  the server and the browser split it
        Then:  only "- " first on its line is a list's item; the others stay text
        """
        said = "* star\n  - indented\n- dash"
        self.assertEqual([(one["k"], one["t"] or one["i"]) for one in vocab.blocks(said)],
                         [("p", "* star"), ("p", "  - indented"), ("ul", ["dash"])])
        node = _node(f"const blocks = {vocab.BLOCKS_JS}; console.log(JSON.stringify(blocks({json.dumps(said)})));")
        self.assertEqual([one["k"] for one in json.loads(node)], ["p", "p", "ul"])

    def test_1_2084_a_draft_skips_draft_false_fields_and_reads_as_the_submit(self) -> None:
        """
        Scenario 1.2084: ui.form(draft=True) as built; lexDraftKeeps; a repeat at its cap
        Given: the note form with a draft=False code field and a file field
        When:  it is built; node asks which names a draft keeps; 500 rows of three fields are cleaned
        Then:  the keeper is told to skip "code" and reads the form with RFDS's rfdsFormEntries; the browser keeps
               neither the code, nor files; a repeat at its cap is still a draft
        """
        text = _text(note_form(draft=True).build(Build(page="t1ix_note_d2", route="/t1ix/note2")))
        self.assertIn('"code"', text.split("LexFormDraft")[1][:4000])
        self.assertIn("rfdsFormEntries", text)
        kept = _node(pure_js() + "console.log(JSON.stringify(['title', 'code', 'points.0.what', 'doc__files']"
                     ".map((n) => lexDraftKeeps(n, ['code']))));")
        self.assertEqual(json.loads(kept), [True, False, True, False])
        many = {f"points.{n}.what": "x" for n in range(1500)}
        self.assertIsNotNone(drafts.cleaned(KEY, many))

    def test_1_2085_declarations_are_checked_and_rows_stand_apart(self) -> None:
        """
        Scenario 1.2085: ui.stat(note=) of the wrong type; the rows' heading; a limit of infinity
        Given: a stat with a number as its note
        When:  it is declared; lex-app's stylesheet is read; infinity is turned into bytes
        Then:  the note is refused when declared; the rows' legend has space under it (a spacing token, no
               colour); infinity takes no bytes
        """
        from lex.lex_app.reflex.design import lex_head_components

        with self.assertRaises(TypeError):
            ui.stat("Tickets sold", 41, note=12)
        css = "\n".join(str(one) for one in lex_head_components())
        self.assertIn("fieldset[data-lex-field-rows] > legend", css)
        self.assertEqual(uploads.bytes_within(float("inf"), 1000), 0)
        self.assertIn("No file can be added now.", uploads.too_large("m.txt", 0))


class TestCluster01ix_ReviewRound2(SimpleTestCase):
    """1.2086-1.2089: the re-review's R-1..R-4."""

    def setUp(self) -> None:
        SEEN.clear()
        TICKETS.clear()

    def test_1_2086_an_ask_before_the_page_opened_answers_the_address_asked_for(self) -> None:
        """
        Scenario 1.2086: State.ui_draft_ask(form, "/t1ix/rec/2") sent BEFORE ui_open of /t1ix/rec/2 (the form's ask is
                         queued before the navigation's opener)
        Given: a note typed at /t1ix/rec/1
        When:  the tab moves to /t1ix/rec/2 and the form asks before the page's ui_open; then the page opens
        Then:  record 2 gets nothing (null, labelled with its own address), never record 1's input
        """
        note_form(draft=True).build(Build(page="t1ix_rec", route="/t1ix/rec/[key]"))

        async def steps(h):
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0, path="/t1ix/rec/1")).wait_all()
            await h.navigate("/t1ix/rec/2")
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/t1ix/rec/2")).wait_all()
            await (await h.send(State, "ui_open", page="/t1ix/rec/[key]")).wait_all()
            return _answers(h)

        (answer,) = _session(steps, "/t1ix/rec/1")
        self.assertNotIn("Budget review", answer)
        self.assertIn(", null, ", answer)
        self.assertIn("/t1ix/rec/2", answer)

    def test_1_2087_a_raw_hold_stays_when_the_person_leaves_and_comes_back(self) -> None:
        """
        Scenario 1.2087: a raw ui.hold across navigation (one at a time, as for lex.ui's own runs)
        Given: the raw side holds the desk page
        When:  the tab opens another page and comes back; Approve is pressed; the raw side gives the hold back by
               its ticket; Approve is pressed
        Then:  Approve is refused in the hold's words after coming back, and runs once the ticket gave it back
        """
        async def steps(h):
            await (await h.send(IxDesk, "raw_take")).wait_all()
            await h.navigate("/t1ix/other")
            await (await h.send(State, "ui_open", page="/t1ix/other")).wait_all()
            await h.navigate(DESK)
            await (await h.send(State, "ui_open", page=DESK)).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            refused = _toasts(h)
            await (await h.send(IxDesk, "raw_release")).wait_all()
            await (await h.send(IxDesk, "approve")).wait_all()
            return refused

        refused = _session(steps, DESK)
        self.assertTrue(any("Saving the plan is running" in one for one in refused), "still held after coming back")
        self.assertEqual(SEEN.count("approve"), 1, "it ran only after the ticket gave the hold back")

    def test_1_2088_save_and_continue_counts_only_its_own_send_and_goes_back_for_back(self) -> None:
        """
        Scenario 1.2088: lexSaveStep with an earlier send still running; lexGoArgs (node)
        Given: Save and continue pressed while an earlier send of the form runs
        When:  the earlier send succeeds (sent moves while it runs); it ends; Save's own send succeeds; the blocked
               move was Back, a replace, a push
        Then:  Save's send waits for the earlier one -- no leave on the earlier success, a send once it ended --
               and only Save's own success leaves; Back goes back, a replace replaces, a push pushes
        """
        said = _node(pure_js() + "const s0 = lexSaveStep(null, {type: 'save', sent: 1, answer: 'a', running: true, "
                     "now: 0, to: {path: '/next', action: 'POP'}});"
                     "const s1 = lexSaveStep(s0.pending, {type: 'update', sent: 2, answer: 'a', running: true, now: 5});"
                     "const s2 = lexSaveStep(s1.pending, {type: 'update', sent: 2, answer: 'a', running: false, now: 6});"
                     "const s3 = lexSaveStep(s2.pending, {type: 'update', sent: 3, answer: 'a', running: false, now: 9});"
                     "console.log(JSON.stringify([s0.submit, s1.go, s1.submit, s2.submit, s3.go, "
                     "lexGoArgs({path: '/x', action: 'POP', delta: -1}), lexGoArgs({path: '/x', action: 'REPLACE'}), "
                     "lexGoArgs({path: '/x', action: 'PUSH'})]));")
        early, early_go, early_submit, sends, leaves, back, replace, push = json.loads(said)
        self.assertEqual((early, early_go, early_submit), (False, None, False), "the earlier success is not Save's")
        self.assertTrue(sends, "Save's own send goes once the earlier one ended")
        self.assertEqual(leaves, {"path": "/next", "action": "POP"})
        self.assertEqual(back, ["go", -1])
        self.assertEqual(replace, ["path", "/x", {"replace": True}])
        self.assertEqual(push, ["path", "/x", {"replace": False}])
        text = _text(note_form(guard="save").build(Build(page="t1ix_note", route="/t1ix/note")))
        self.assertIn("running", text.split("LexFormGuard")[1][:3000], "the guard knows when a send runs")

    def test_1_2089_one_address_source_also_under_a_base_path(self) -> None:
        """
        Scenario 1.2089: drafts under a base path (the browser's path /app/t1ix/rec/1, the router's /t1ix/rec/1)
        Given: the note form on a record route served under /app
        When:  a keep arrives with the browser's path; the form asks with it; another record's browser path asks
        Then:  the keep is kept and found by the same path; the other record gets nothing; the browser side reads the
               address from one source (the browser's own path), never React Router's location for the slot
        """
        note_form(draft=True).build(Build(page="t1ix_rec", route="/t1ix/rec/[key]"))

        async def steps(h):
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0,
                                path="/app/t1ix/rec/1")).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/app/t1ix/rec/1")).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/app/t1ix/rec/2")).wait_all()
            return _answers(h)

        with mock.patch.object(drafts, "base_path", return_value="/app"):     # served under /app
            mine, other = _session(steps, "/t1ix/rec/1")
        self.assertIn("Budget review", mine)
        self.assertIn(", null, ", other)
        from lex.test_project.tests.init.test_1ix_ui_batch_n import FORMS_JS

        source = FORMS_JS.read_text()
        self.assertNotIn("useLocation().pathname", source)
        self.assertIn("const path = here();", source)


GONE_BOOT = "0" * 32


class TestCluster01ix_ReviewRound3(SimpleTestCase):
    """1.2098-1.2101: the third review's N2-1..N2-4 (1.2090-1.2097 are batch P's 1iy)."""

    def setUp(self) -> None:
        SEEN.clear()
        TICKETS.clear()

    async def _reopen(self, h):
        await h.navigate(DESK)
        await (await h.send(State, "ui_open", page=DESK)).wait_all()      # the page opener sweeps gone processes

    def test_1_2098_a_raw_hold_of_a_gone_process_is_freed_by_the_sweep(self) -> None:
        """
        Scenario 1.2098: a raw hold left by a process that is gone (its finally never ran), no lex.ui run in the tab
        Given: the desk page held by a raw hold that names a gone process, and no run of that process in the tab
        When:  the page is opened again (the sweep runs); Approve is pressed
        Then:  the hold is freed by its own process being gone, and Approve runs
        """
        async def steps(h):
            await h.set_fields(State, _ui_exclusive={DESK: {"key": "raw|left-behind", "words": "Saving the plan",
                                                            "working": "yes", "boot": GONE_BOOT}})
            await self._reopen(h)
            await (await h.send(IxDesk, "approve")).wait_all()
            return dict((await h._state(State))._ui_exclusive)

        held = _session(steps, DESK)
        self.assertEqual(held, {}, "the gone process's hold is freed")
        self.assertEqual(SEEN.count("approve"), 1)

    def test_1_2099_a_live_raw_hold_survives_the_clearing_of_an_unrelated_dead_run(self) -> None:
        """
        Scenario 1.2099: a raw hold of this process while the sweep clears another run of a gone process
        Given: the raw side holds the desk page (this process); the tab also records a job run of a gone process
        When:  the page is opened again (the sweep clears the dead run); Approve is pressed
        Then:  the raw hold stays (Approve refused in its words); the browser never sees the hold's process
        """
        async def steps(h):
            await (await h.send(IxDesk, "raw_take")).wait_all()
            await h.set_fields(State, _ui_boots={"Other.job|": GONE_BOOT})
            await self._reopen(h)
            await (await h.send(IxDesk, "approve")).wait_all()
            return _toasts(h), dict((await h.fields(State))["ui_exclusive"])

        refused, shown = _session(steps, DESK)
        self.assertTrue(any("Saving the plan is running" in one for one in refused), "the live hold survives")
        self.assertEqual(SEEN.count("approve"), 0)
        self.assertNotIn("boot", shown)

    def test_1_2100_a_draft_path_is_bounded_and_a_base_path_is_stripped_not_matched(self) -> None:
        """
        Scenario 1.2100: draft paths of 3,000 characters, with a control character, and under "/" (no base path)
        Given: the note form on a record route; the app served at the root
        When:  a keep names a path of 3,000 characters ending with the address; an ask names one with a NUL; the
               address "/" is compared with "/x/"; then the app is served under /app and "/app" is compared with "/"
        Then:  the long keep is ignored and the ask answers null; "/x/" is not "/"; "/app" under /app is "/"
        """
        note_form(draft=True).build(Build(page="t1ix_rec", route="/t1ix/rec/[key]"))
        long = "/x" * 1490 + "/t1ix/rec/1"

        async def steps(h):
            await (await h.send(State, "ui_draft_keep", form=KEY, values=TYPED, sent=0, path=long)).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path=long)).wait_all()
            await (await h.send(State, "ui_draft_ask", form=KEY, path="/t1ix/rec/1\x00")).wait_all()
            return _answers(h)

        long_answer, nul_answer = _session(steps, "/t1ix/rec/1")
        self.assertIn(", null, ", long_answer)
        self.assertNotIn("Budget review", long_answer)
        self.assertIn(", null, ", nul_answer)
        self.assertFalse(drafts.same_address("/x/", "/"))
        self.assertTrue(drafts.same_address("/", "/"))
        with mock.patch.object(drafts, "base_path", return_value="/app"):
            self.assertTrue(drafts.same_address("/app", "/"))
            self.assertTrue(drafts.same_address("/app/t1ix/rec/1", "/t1ix/rec/1"))
            self.assertFalse(drafts.same_address("/other/t1ix/rec/1", "/t1ix/rec/1"))

    def test_1_2101_a_blocked_forward_is_replayed_as_forward(self) -> None:
        """
        Scenario 1.2101: lexPopDelta and lexGoArgs for a blocked Back, a blocked Forward and an unknown POP (node)
        Given: history entries 4 (shown) and 3 or 5 (where Back or Forward went)
        When:  the way is worked out and replayed
        Then:  Back goes -1, Forward +1; a POP whose way is unknown stays (never the wrong way)
        """
        said = _node(pure_js() + "console.log(JSON.stringify([lexPopDelta(4, 3), lexPopDelta(4, 5), "
                     "lexPopDelta(undefined, 5), lexGoArgs({action: 'POP', delta: lexPopDelta(4, 5)}), "
                     "lexGoArgs({action: 'POP', delta: lexPopDelta(4, 3)}), lexGoArgs({action: 'POP', delta: null})]));")
        self.assertEqual(json.loads(said), [-1, 1, None, ["go", 1], ["go", -1], ["stay"]])
