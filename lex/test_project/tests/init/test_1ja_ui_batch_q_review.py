"""lex.ui batch Q, review round 1: a view that is lost fails closed; reads run while viewing; rules copy; rows reuse.

Intent: viewing the app as someone (``ui.view_as``) promises a read-only tab. That promise must hold whatever happens
to the server process holding it: a view whose record cannot be resolved must refuse writes, run reads as the
signed-in person, clear its banner and say that it ended -- never let a write through while the banner still claims a
view. While viewing, lex.ui's own reads (a dialog's check and load, a field's ``on_change=``, searches) must run; a job
that started before the view must stop writing once it begins; a dialog or review opened as one person is never
confirmed as the other; a file drop is refused. A rule across fields must not change the handler's values, nor flood
the log. A repeat's Add must never stop below its cap.

Data in these tests is invented (meetings, notes, people). Cluster 1ja -- scenarios 1.2137-1.2143. Type: U (Reflex's
own event processor through ui.testing; parts built and compiled).
Covers: lex/lex_app/reflex/ui/viewing.py (the record in the tab's state, settle, refuse_write, begin/end closing),
lex/lex_app/reflex/ui/handlers.py (reads while viewing), lex/lex_app/reflex/ui/pages/dialogs.py (reads),
lex/lex_app/reflex/ui/uploads.py, lex/lex_app/reflex/ui/forms.py (failing: copies, logged once),
lex/lex_app/reflex/ui/pages/forms.py (row numbers used again), docs_site/content/make-it-your-app/navigation.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1ja_ui_batch_q_review.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from pathlib import Path
from unittest.mock import patch

import pytest
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
GO = threading.Event()
GRANTED = {"on": True}
SUPPORT = {"realm_access": {"roles": ["support"]}}


def may_view_as(user, person):
    return GRANTED["on"] and "support" in user.roles


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


class Notes:
    """A stand-in for lex-app's API: what was asked of it."""

    def __init__(self):
        self.calls = []

    def list(self, model, **kwargs):
        self.calls.append(("list", model))
        return []

    def create(self, model, data):
        self.calls.append(("create", model))
        return {"id": 1}


class JbDesk(ui.State):
    """A support desk viewing the app as the person who asked for help."""

    @ui.action(while_viewing=True)
    def view_as(self, who: str):
        ui.view_as.begin(self, ui.Person(who, {"anna": "Anna Berg"}.get(who, who)))

    @ui.action(while_viewing=True)
    def stop_viewing(self):
        ui.view_as.end(self)

    @ui.load
    def read(self):
        acting = ui.view_as.person()
        SEEN.append(("read", self.user.id, acting.id if acting else None))

    @ui.action
    def rename(self):
        SEEN.append("rename")

    @ui.action
    def may_open(self, key: str):
        SEEN.append(("check", key))

    @ui.action
    def reach(self, key: str):
        SEEN.append(("load", key))

    @ui.action
    def save_note(self, key: str, values):
        SEEN.append(("save", key))

    @ui.job
    def file_notes(self):
        GO.wait(5)
        self.api.create("Note", {"text": "Called back."})
        SEEN.append("filed")

    @ui.action
    def topic_changed(self, values):
        SEEN.append(("changed", values["topic"]))

    @ui.action
    def send_topic(self, values):
        SEEN.append(("sent", values["topic"]))

    @ui.action
    def attach(self, values):
        SEEN.append("attached")


DESK = "/t1jb/desk"
NOTE = ui.dialog("Add a note", fields=[ui.field("text")], submit=JbDesk.save_note, check=JbDesk.may_open,
                 load=JbDesk.reach)


def _page():
    text = ui.record(title="Desk", sections=[ui.section("Desk", ui.button("Add a note", "n-1", opens=NOTE))]).build(
        Build(page="t1jb_desk", route=DESK))
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', str(text))
    return found[0]


async def _viewing(h) -> None:
    await (await h.send(JbDesk, "view_as", who="anna")).wait_all()


class _Viewing(SimpleTestCase):
    def setUp(self) -> None:
        from lex.lex_app.reflex.ui import viewing

        SEEN.clear()
        GO.clear()
        GRANTED["on"] = True
        ui.view_as(may=may_view_as)
        self.addCleanup(viewing.forget)

    def run_as_sam(self, steps, api=None):
        async def scenario():
            async with testing.Harness(user="sam", token=f"tab-jb-{time.monotonic_ns()}", claims=SUPPORT,
                                       api=api or Notes()) as h:
                await h.open_tab(DESK)
                await (await h.send(State, "ui_open", page=DESK)).wait_all()
                return await steps(h)

        return asyncio.run(scenario())


class TestCluster01ja_ReviewLostView(_Viewing):
    """1.2137-1.2138: a view that is lost, expires, is no longer granted or cannot be checked fails closed."""

    def test_1_2137_a_lost_view_never_lets_a_write_through(self) -> None:
        """
        Scenario 1.2137: the reviewer's probe, and a record that cannot be read
        Given: sam (support) views the app as anna
        When:  this process's private store and its review keys are emptied (a reconnect to another worker, an
               eviction); a write is pressed and a load reads; then the tab's view record is made unreadable; a write
               is pressed, a load reads, a write is pressed again
        Then:  the view survives the process's memory -- it is kept in the tab's own state: the write is refused, the
               load acts for anna, the banner still says the view that is in force; the unreadable record ends the
               view: the write is refused in words ("... has ended: nothing was changed"), the banner clears, the load
               acts for nobody, and only the next write runs (as sam)
        """
        from lex.lex_app.reflex.ui import private, review

        async def steps(h):
            out = {}
            await _viewing(h)
            private.clear()
            review.clear()
            await (await h.send(JbDesk, "rename")).wait_all()
            await (await h.send(JbDesk, "read")).wait_all()
            out["kept"] = ((await h.fields(State))["ui_viewing"], _toasts(h))
            h.results.clear()
            await h.set_fields(State, _ui_view={"owner": "sam", "binding": "", "name": "Anna Berg", "id": None})
            await (await h.send(JbDesk, "rename")).wait_all()
            out["ended"] = ((await h.fields(State))["ui_viewing"], _toasts(h))
            await (await h.send(JbDesk, "read")).wait_all()
            await (await h.send(JbDesk, "rename")).wait_all()
            return out

        out = self.run_as_sam(steps)
        self.assertEqual(out["kept"][0], "Anna Berg", "the view is still in force: its banner stays")
        self.assertTrue(any("nothing can be changed" in one for one in out["kept"][1]), out["kept"][1])
        self.assertEqual(out["ended"][0], "", "the banner no longer claims a view")
        self.assertTrue(any("has ended: nothing was changed" in one for one in out["ended"][1]), out["ended"][1])
        self.assertEqual(SEEN, [("read", "sam", "anna"), ("read", "sam", None), "rename"])

    def test_1_2138_an_expired_refused_or_unreachable_view_fails_closed(self) -> None:
        """
        Scenario 1.2138: a view's times, may= no longer granting, the record out of reach
        Given: sam views the app as anna
        When:  two hours pass without an event and a write is pressed; sam views again, may= stops granting, a load
               reads and a write is pressed; sam views again and the record cannot be reached while a write and a load
               run
        Then:  past its idle time the view has ended -- the write refused in words, the banner cleared; once may= no
               longer grants, the banner clears at the next event, the load acts for nobody and the write is refused
               in words that the view ended; unreachable, the write is refused ("cannot be checked") and the load runs
               with nobody acting
        """
        from lex.lex_app.reflex.ui import viewing

        async def steps(h):
            out = {}
            await _viewing(h)
            later = time.time() + 2 * 3600
            with patch.object(viewing, "_now", lambda: later):
                await (await h.send(JbDesk, "rename")).wait_all()
            out["idle"] = ((await h.fields(State))["ui_viewing"], _toasts(h))
            h.results.clear()
            await _viewing(h)
            GRANTED["on"] = False
            await (await h.send(JbDesk, "read")).wait_all()
            out["banner"] = (await h.fields(State))["ui_viewing"]
            await (await h.send(JbDesk, "rename")).wait_all()
            out["revoked"] = _toasts(h)
            h.results.clear()
            GRANTED["on"] = True
            await _viewing(h)

            async def unreachable(state, change):
                raise RuntimeError("the state store is away")

            with patch.object(viewing, "_with_ui", unreachable), patch.object(viewing, "_peek", unreachable):
                await (await h.send(JbDesk, "rename")).wait_all()
                await (await h.send(JbDesk, "read")).wait_all()
            out["unreachable"] = _toasts(h)
            return out

        out = self.run_as_sam(steps)
        self.assertEqual(out["idle"][0], "")
        self.assertTrue(any("has ended" in one for one in out["idle"][1]), out["idle"][1])
        self.assertEqual(out["banner"], "", "no longer granted: the banner clears at once")
        self.assertTrue(any("has ended" in one for one in out["revoked"]), out["revoked"])
        self.assertTrue(any("cannot be checked" in one for one in out["unreachable"]), out["unreachable"])
        self.assertNotIn("rename", SEEN)
        self.assertEqual(SEEN, [("read", "sam", None), ("read", "sam", None)])


class TestCluster01ja_ReviewReadsWhileViewing(_Viewing):
    """1.2139: lex.ui's reads run while viewing; a job started before stops writing; switching closes what is open."""

    def test_1_2139_reads_run_writes_stop_and_nothing_crosses_a_switch(self) -> None:
        """
        Scenario 1.2139: a dialog's check and load, a field's on_change while viewing; a job started before the view;
        an open dialog when the view begins
        Given: a desk with a dialog (check=, load=) and a live form (on_change=); a job that writes once released
        When:  sam opens the dialog, then begins viewing; opens it again and types into the live form; starts the job
               before viewing, begins the view while it runs, and releases it
        Then:  beginning the view closed the dialog opened before it; while viewing the dialog's check and load run,
               and so does the field's on_change; the job's write through self.api is refused once the view began
        """
        ident = _page()
        ui.form(title="Topic", submit=JbDesk.send_topic,
                fields=[ui.field("topic", on_change=JbDesk.topic_changed)]).build(Build(page="t1jb_topic",
                                                                                         route="/t1jb/topic"))
        api = Notes()

        async def steps(h):
            out = {}
            await (await h.send(State, "ui_dialog", dialog=ident, args=["n-1"])).wait_all()
            out["before"] = (await h._state(State)).ui_asking
            await _viewing(h)
            out["closed"] = (await h._state(State)).ui_asking
            SEEN.clear()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["n-2"])).wait_all()
            await h.fill(JbDesk.send_topic, {"topic": ""}, start=True)
            await h.fill(JbDesk.send_topic, {"topic": "Budget"})
            out["reads"] = list(SEEN)
            await (await h.send(JbDesk, "stop_viewing")).wait_all()
            running = await h.send(JbDesk, "file_notes")
            await asyncio.sleep(0.3)
            await _viewing(h)
            GO.set()
            await running.wait_all()
            out["job"] = _toasts(h)
            return out

        out = self.run_as_sam(steps, api=api)
        self.assertEqual(out["before"], ident)
        self.assertEqual(out["closed"], "", "a dialog opened as sam does not stay open for the view")
        self.assertIn(("check", "n-2"), out["reads"])
        self.assertIn(("load", "n-2"), out["reads"])
        self.assertIn(("changed", "Budget"), out["reads"])
        self.assertNotIn(("create", "Note"), api.calls, "the job's write is refused once the view began")
        self.assertNotIn("filed", SEEN)
        self.assertTrue(any("nothing can be changed" in one for one in out["job"]), out["job"])


class TestCluster01ja_ReviewUploads(_Viewing):
    """1.2140: a file dropped while viewing is refused."""

    def test_1_2140_a_file_drop_is_refused_while_viewing(self) -> None:
        """
        Scenario 1.2140: a file field while viewing
        Given: a form with a file field
        When:  sam drops a file; begins viewing as anna; drops another
        Then:  the first is taken; the second is refused at the field in words and the field holds the first only
        """
        ui.form(title="Attach", submit=JbDesk.attach, fields=[
            ui.field("scan", kind="file", accept=[".txt"], max_files=3)]).build(Build(page="t1jb_attach",
                                                                                     route=DESK))

        async def steps(h):
            first = await h.upload(JbDesk.attach, "scan", {"a.txt": b"first"})
            await _viewing(h)
            second = await h.upload(JbDesk.attach, "scan", {"b.txt": b"second"})
            fields = await h.fields(State)
            held = [one["name"] for files in dict(fields["ui_uploads"]).values() for one in files]
            return first, held, " ".join(dict(fields["ui_invalid"]).values())

        first, held, said = self.run_as_sam(steps)
        self.assertEqual(first, 202)
        self.assertEqual(held, ["a.txt"], "the second file is not staged")
        self.assertIn("nothing can be changed", said)


# -- Q-5 / Q-6: a rule copies, and is logged once ----------------------------------------------------------------------

def _grows(values):
    values["items"].append({"title": "Added by a rule"})
    return True


def _fails(values):
    raise RuntimeError("the rule's own mistake")


class JbRules(ui.State):
    """A meeting's items; a rule that changes what it is given, another that fails."""

    @ui.action
    def plan(self, values):
        SEEN.append([row["title"] for row in values["items"]])

    @ui.action
    def plan_broken(self, values):
        SEEN.append("broken")


class TestCluster01ja_ReviewRules(SimpleTestCase):
    """1.2141: a rule gets a copy of the values; a failing rule is logged once per form opening."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2141_a_rule_copies_the_values_and_is_logged_once(self) -> None:
        """
        Scenario 1.2141: ui.check over rows that changes them; one that raises in a live form
        Given: a meeting form whose rule appends to the rows it is given; a live form whose rule raises
        When:  the first is sent with one item; the second is filled in three times
        Then:  the handler gets the one item it was sent; the raising rule is logged once
        """
        ui.form(title="Plan", submit=JbRules.plan, fields=[ui.repeat("items", [ui.field("title")])],
                checks=[ui.check("Items", _grows, fields=["items"])]).build(Build(page="t1jb_plan", route="/t1jb/plan"))
        ui.form(title="Broken", submit=JbRules.plan_broken, fields=[ui.field("title")], missing=True,
                checks=[ui.check("A title that can be judged", _fails, fields=["title"])]).build(
            Build(page="t1jb_broken", route="/t1jb/broken"))

        async def steps(h):
            await (await h.send(JbRules, "plan", values={"items.0.title": "Budget"})).wait_all()
            await h.fill(JbRules.plan_broken, {"title": ""}, start=True)
            with self.assertLogs("lex.lex_app.reflex.ui.forms", level="ERROR") as logged:
                for text in ("Bud", "Budg", "Budget"):
                    await h.fill(JbRules.plan_broken, {"title": text})
            return logged.output

        async def scenario():
            async with testing.Harness(user="anna", token="tab-jb-rules") as h:
                await h.open_tab("/t1jb/broken")
                await (await h.send(State, "ui_open", page="/t1jb/broken")).wait_all()
                return await steps(h)

        logged = asyncio.run(scenario())
        self.assertEqual(SEEN, [["Budget"]], "the rule's change never reaches the handler")
        self.assertEqual(sum("A title that can be judged" in one for one in logged), 1, logged)


# -- Q-7: row numbers used again ----------------------------------------------------------------------------------------

class JbRows(ui.State):
    @ui.action
    def save(self, values):
        SEEN.append(len(values["items"]))


class TestCluster01ja_ReviewRowNumbers(SimpleTestCase):
    """1.2142: Add never stops below the cap; a number used again starts as a new row."""

    def test_1_2142_add_takes_the_lowest_free_number_and_a_reused_row_starts_new(self) -> None:
        """
        Scenario 1.2142: the compiled repeat
        Given: a repeat of at most 3 rows with a text and a box
        When:  it is compiled
        Then:  Add (and grow) take the lowest number no shown row holds; Add is greyed only by the rows shown; Remove
               remembers the number and forgets what the browser held for it; a number used again starts as a new row
        """
        form = ui.form(title="Agenda", submit=JbRows.save, fields=[
            ui.repeat("items", [ui.field("topic"), ui.field("led", kind="bool")], max=3, grow=True)])
        _, code = compile_page("/t1jb/rows", form.build(Build(page="t1jb_rows", route="/t1jb/rows")))
        self.assertIn("while (rows.includes(n)) n++", code)
        self.assertNotIn("Lexnext", code, "no counter that runs out")
        self.assertNotIn(">= 1000", code)
        self.assertIn("Lexgone", code)
        self.assertRegex(code, r"\.includes\(number_rx_state_\) \?", "a number used again starts as a new row")
        self.assertIn("delete left[k]", code, "Remove forgets what the browser held for the row")


class TestCluster01ja_ReviewDocs(SimpleTestCase):
    """1.2143: the docs name what lex.ui does not guard while viewing, and how a view fails closed."""

    def test_1_2143_the_docs_list_the_unguarded_paths(self) -> None:
        """
        Scenario 1.2143: navigation.md and while_viewing='s docstring
        Given: the docs
        When:  they are read
        Then:  they name the ORM, @ui.custom and raw Reflex handlers, the API client used directly and
               self.api._call as unguarded; a lost view's words; a file drop refused; while_viewing= says only
               self.api writes are refused in its body
        """
        root = Path(__file__).resolve().parents[4]
        page = (root / "docs_site" / "content" / "make-it-your-app" / "navigation.md").read_text()
        for words in ("ORM", "@ui.custom", "raw Reflex event handler", "self.api._call", "LexApi", "has ended",
                      "file\n  dropped", "fails closed"):
            self.assertIn(words, page)
        from lex.lex_app.reflex.ui import handlers

        self.assertIn("only ``self.api`` writes are refused", handlers.action.__doc__)
