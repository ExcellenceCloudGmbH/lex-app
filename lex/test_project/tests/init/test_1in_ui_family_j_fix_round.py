"""lex.ui family J, fix round: a form's checks read the submit's state, typing in a search box keeps the visit, rows the
server dropped are told, malformed rows in a live form are refused by outcome, and a rebuilt page forgets its boxes.

Intent: a form shows the rows and options of its submit's state, so every handler that receives its values -- a button
beside the submit, a field's or a row's ``on_change=`` -- is checked against exactly those, whichever state the handler
is on. Typing in a ``ui.find(query=)`` box only writes the text back to the address: the visit goes on, so the files a
form holds, its messages and the sections revealed survive the next step moved and a reconnect. A row the page drew
that the server no longer holds refuses the field instead of dropping the person's value unsaid. A project's
malformed rows in a live form are its mistake, logged, never an exception per keystroke. A regression runs a button
with a value its form refused, starts a new visit after a search, saves rows without one the person filled in, raises
out of ``ui_form_live``, or keeps a ``query=`` a rebuilt page no longer declares.
Cluster 1in -- scenarios 1.1862-1.1873 (1.1872: re-review R1-1; 1.1873: R2-1). Type: I.
Covers: lex/lex_app/reflex/ui/forms.py (Receives.owner, owner_of, receive, _field_rows, live_event),
lex/lex_app/reflex/ui/handlers.py (action and job checks read the owner; marks), lex/lex_app/reflex/ui/pages/forms.py
(aside, live_of: the owner; aside's placement), lex/lex_app/reflex/ui/state.py (ui_find,
ui_open's step-move and reconnect tests), lex/lex_app/reflex/ui/pages/finds.py (params_of, forget),
lex/lex_app/reflex/ui/pages/steps.py (only_moved, same_address: the page's query= parameters set aside),
lex/lex_app/reflex/ui/pages/declare.py (forget_built).
Run: python -m lex pytest lex/test_project/tests/init/test_1in_ui_family_j_fix_round.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import os
import pathlib
import tempfile
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, results, review, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, rows_table
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
SAVED: list = []
SENT: list = []
NUMBER = "Enter a number, such as 1250.50."
CHANGED = "These rows changed while you edited them. Check them and send again."


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab-in") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route.split("?")[0])).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


# -- J-1: a form's checks read the submit's state -------------------------------------------------------------------

class InClose(ui.State):
    """A closing whose rows and options are the submit's."""

    rows: list[dict] = [{"key": "d", "label": "Valuation date", "kind": "date", "required": True},
                        {"key": "n", "label": "Copies", "kind": "number"}]
    bases: list[str] = ["Fair value"]

    @ui.action
    def close(self, values):
        SENT.append(values)


class InTemplates(ui.State):
    """Templates kept on a state of their own, holding other rows and other options."""

    rows: list[dict] = []
    bases: list[str] = ["Liquidation"]

    @ui.action
    def save_template(self, values):
        SAVED.append(values)

    @ui.action
    def basis_changed(self, values):
        SEEN.append(("basis", values["basis"], values["rows"]))

    @ui.action
    def line_changed(self, row, values):
        SEEN.append(("line", row, values["lines"][row]["basis"]))


CLOSE = "/t1in/close"
BAD = {"rows.0": "", "rows.0.__key": "d", "rows.1": "zz", "rows.1.__key": "n", "basis": "Liquidation",
       "lines.0.basis": "Fair value"}
GOOD = {"rows.0": "2026-03-31", "rows.0.__key": "d", "rows.1": "2", "rows.1.__key": "n", "basis": "Fair value",
        "lines.0.basis": "Fair value"}


def close_form():
    return ui.form(title="Close", submit=InClose.close, fields=[
        ui.field_rows("rows", InClose.rows),
        ui.field("basis", options=InClose.bases, on_change=InTemplates.basis_changed),
        ui.repeat("lines", [ui.field("basis", options=InClose.bases, on_change=InTemplates.line_changed)], max=3)],
        buttons=[ui.button("Save as template", InTemplates.save_template)])


# -- J-2: typing in a query= box keeps the visit ---------------------------------------------------------------------

class InWork(ui.State):
    """A tool page with a search box and steps."""

    @rx.var
    def why_review_waits(self) -> str:
        return "Finish the first two steps."

    @ui.rows
    def people(self, search):
        return [one for one in ({"id": "1", "name": "Ada"}, {"id": "2", "name": "Grace"})
                if search.lower() in one["name"].lower()]

    @ui.action
    def save(self, values):
        SENT.append(values)


WORK = "/t1in/work"
DESK = "/t1in/desk"


def _work_form():
    return ui.fields([ui.field("name", required=True), ui.field("doc", kind="file", accept=[".txt"])],
                     submit=InWork.save)


def work_page(box):
    return ui.record(title="Work", sections=[
        ui.section("Search", box, ui.table(InWork.people, columns=["name"], search=box)),
        ui.section("Steps", ui.steps([ui.step("One", body=[_work_form()]),
                                      ui.step("Two", body=[ui.text("The second step.")])]))])


WORK3 = "/t1in/work3"


def work3_page(box):
    """The tool page with a third step that stays locked."""
    return ui.record(title="Work", sections=[
        ui.section("Search", box, ui.table(InWork.people, columns=["name"], search=box)),
        ui.section("Steps", ui.steps([ui.step("One", body=[_work_form()]),
                                      ui.step("Two", body=[ui.text("The second step.")]),
                                      ui.step("Review", body=[ui.text("The review.")],
                                              locked=InWork.why_review_waits)]))])


def desk_page(box):
    """The same without steps: only a reconnect can keep its visit."""
    return ui.record(title="Desk", sections=[
        ui.section("Search", box, ui.table(InWork.people, columns=["name"], search=box)),
        ui.section("Form", _work_form())])


async def _held_by_the_visit(h, feed):
    """Stage a file and a field message, reveal a section, then type in the box: what a new visit would drop."""
    taken = await h.upload(InWork.save, "doc", {"notes.txt": b"n"})
    await (await h.send(InWork, "save", values={"name": ""})).wait_all()
    await h.set_fields(State, ui_revealed=["marker"])
    return taken, (await h.fields(State))["ui_visit"]


def _what_the_visit_holds(fields, feed):
    return (fields["ui_visit"], list(fields["ui_revealed"]), fields["ui_invalid"].get("InWork.save|name"),
            [one["name"] for one in fields["ui_uploads"].get(f"{__name__}.InWork.save|doc", [])],
            dict(fields["ui_found"]).get(feed))


# -- m-1, m-2, m-3, m-4 ----------------------------------------------------------------------------------------------

BOTH = [{"key": "d", "label": "Date", "kind": "date"}, {"key": "n", "label": "Number", "kind": "number"}]


class InRows(ui.State):
    rows: list[dict] = list(BOTH)

    @ui.action
    def save_rows(self, values):
        SAVED.append(values["rows"])


class InBroken(ui.State):
    rows: list[dict] = [{"key": "d", "label": "Date", "kind": "date", "required": True}]

    @ui.action
    def save_broken(self, values):
        SENT.append(values)


class InLines(ui.State):
    @ui.action
    def line_changed(self, row, values):
        SEEN.append(("line", row))

    @ui.action
    def order(self, values):
        SENT.append(values)


class InButton(ui.State):
    ok: bool = False

    @rx.var
    def why(self) -> str:
        return "" if self.ok else "Set it up first."

    @ui.action
    def kept(self, values):
        SAVED.append(values)

    @ui.action
    def step_send(self, values):
        return None

    @ui.action
    def order_send(self, values):
        return None

    @ui.action
    def order(self, values):
        SENT.append(values)

    @ui.action
    def keep(self, values):
        SAVED.append(values)

    @ui.action
    def shared(self, values):
        SAVED.append(values)

    @ui.action
    def stray(self, values):
        SAVED.append(("stray", values))

    @ui.action
    def form_send(self, values):
        return None


class TestCluster01in_FamilyJFixRound(SimpleTestCase):
    """Cluster 1in: lex.ui family J, fix round."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        for one in (SEEN, SAVED, SENT):
            one.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    # -- J-1 ------------------------------------------------------------------------------------------------------

    def test_01_1862_a_button_on_another_state_is_checked_as_the_submit(self):
        """
        Scenario 1.1862: a buttons= handler of another state than the submit gets exactly the submit's checks
        Given: a closing form whose field_rows and basis options are the submit's state's (InClose), and a "Save as
               template" button whose handler is on InTemplates, which holds no rows and other options
        When: the button is sent with the required date empty, "zz" as copies and a basis only InTemplates offers;
              then with a date, 2 copies and the submit's own basis
        Then: the first runs nothing and marks the date, the copies and the basis at their fields (under the submit's
              key, as the form shows them); the second reaches save_template with the submit's rows typed
        """
        close_form().build(Build(page="t1in_close", route=CLOSE))

        async def steps(h):
            await (await h.send(InTemplates, "save_template", values=BAD)).wait_all()
            refused = list(SAVED), dict((await h.fields(State))["ui_invalid"])
            await (await h.send(InTemplates, "save_template", values=GOOD)).wait_all()
            return refused

        (saved_early, invalid) = _session(steps, CLOSE)
        self.assertEqual(saved_early, [], "the button ran with values its form refuses")
        self.assertEqual(invalid.get("InClose.close|rows.0"), "Enter a value.")
        self.assertEqual(invalid.get("InClose.close|rows.1"), NUMBER)
        self.assertEqual(invalid.get("InClose.close|basis"), "Choose one of the options.")
        self.assertEqual(SAVED, [{"rows": {"d": datetime.date(2026, 3, 31), "n": 2}, "basis": "Fair value",
                                  "lines": [{"basis": "Fair value"}]}])
        self.assertEqual(SENT, [], "the form was never sent")

    def test_02_1863_live_handlers_on_another_state_read_the_submits_rows_and_options(self):
        """
        Scenario 1.1863: a field's and a row's on_change= of another state read the form as its submit does
        Given: the closing form; the basis field and the lines' basis run handlers on InTemplates
        When: the form starts; the basis becomes "Liquidation" (InTemplates' option, not the form's), then "Fair value";
              a line's basis becomes "Liquidation", then "Fair value"
        Then: basis_changed gets None, then "Fair value", each time with the submit's rows typed; line_changed gets the
              row's basis None, then "Fair value"
        """
        close_form().build(Build(page="t1in_close", route=CLOSE))
        start = {**GOOD, "basis": "", "lines.0.basis": ""}
        rows = {"d": datetime.date(2026, 3, 31), "n": 2}

        async def steps(h):
            await h.fill(InClose.close, start, start=True)
            await h.fill(InClose.close, {**start, "basis": "Liquidation"})
            await h.fill(InClose.close, {**start, "basis": "Fair value"})
            await h.fill(InClose.close, {**start, "basis": "Fair value", "lines.0.basis": "Liquidation"})
            await h.fill(InClose.close, {**start, "basis": "Fair value", "lines.0.basis": "Fair value"})

        _session(steps, CLOSE)
        self.assertEqual(SEEN, [("basis", None, rows), ("basis", "Fair value", rows), ("line", 0, None),
                                ("line", 0, "Fair value")])

    # -- J-2 ------------------------------------------------------------------------------------------------------

    def test_03_1864_typing_in_a_query_box_then_moving_a_step_keeps_the_visit(self):
        """
        Scenario 1.1864: the box writes ?q= back to the address; the next step moved is the same visit
        Given: a tool page with a ui.find(query="q") box over a people table and two steps, the first holding a form
               with a required name and a file field
        When: a file is staged, the form sent without a name, a section revealed; "Grace H*" is typed (the browser's
              address becomes ?q=Grace+H* by the box's script); the second step is clicked and the page follows the
              server's redirect
        Then: the redirect keeps q and opens step two; the visit is the same: the file, the name's message, the
              revealed section and the box's text are all still held
        """
        box = ui.find("Search people", query="q")
        page_steps._STEPS.pop(WORK, None)
        ctx = Build(page="t1in_work", route=WORK)
        work_page(box).build(ctx)
        feed = box.feed(ctx)

        async def steps(h):
            taken, visit = await _held_by_the_visit(h, feed)
            await (await h.send(State, "ui_find", feed=feed, text="Grace H*")).wait_all()
            await h.navigate(f"{WORK}?q=Grace+H*")                 # what the box's replaceState leaves
            await (await h.send(State, "ui_step_open", step=1)).wait_all()
            moved = [one.payload.get("path") for one in h.events if str(one.name).endswith("_redirect")]
            await h.navigate(str(moved[-1]))
            await (await h.send(State, "ui_open", page=WORK)).wait_all()
            fields = await h.fields(State)
            return taken, visit, moved[-1], _what_the_visit_holds(fields, feed), dict(fields["ui_steps"]).get(WORK)

        taken, visit, moved, held, step = _session(steps, WORK)
        self.assertEqual(taken, 202)
        self.assertIn("step=two", moved)
        self.assertIn("q=Grace", moved)
        self.assertEqual(step, "two")
        self.assertEqual(held, (visit, ["marker"], "Enter a value.", ["notes.txt"], "Grace H*"),
                         "moving a step after typing started a new visit")

    def test_04_1865_typing_in_a_query_box_then_a_reconnect_keeps_the_visit(self):
        """
        Scenario 1.1865: a reconnect at the address the box wrote is the same visit, however the browser encoded it
        Given: a desk page (no steps) with the ui.find(query="q") box and the form with a file field
        When: a file is staged, the form sent without a name, a section revealed; "Ada*" is typed (the browser writes
              ?q=Ada*, where the server would write %2A); the socket drops and Reflex reconnects on that address
        Then: the reconnect is the same visit: nothing it held is dropped, and the box still holds "Ada*"
        """
        box = ui.find("Search people", query="q")
        ctx = Build(page="t1in_desk", route=DESK)
        desk_page(box).build(ctx)
        feed = box.feed(ctx)

        async def steps(h):
            taken, visit = await _held_by_the_visit(h, feed)
            await (await h.send(State, "ui_find", feed=feed, text="Ada*")).wait_all()
            await h.navigate(f"{DESK}?q=Ada*")
            await (await h.send(rx.State, "hydrate", _router_data={"sid": "socket-2"})).wait_all()
            await (await h.send(State, "ui_open", page=DESK, _router_data={"sid": "socket-2"})).wait_all()
            return taken, visit, _what_the_visit_holds(await h.fields(State), feed)

        taken, visit, held = _session(steps, DESK)
        self.assertEqual(taken, 202)
        self.assertEqual(held, (visit, ["marker"], "Enter a value.", ["notes.txt"], "Ada*"),
                         "a reconnect after typing started a new visit")

    def test_05_1866_a_page_rebuilt_without_query_forgets_its_box_parameter(self):
        """
        Scenario 1.1866: a page compiled again without query= neither starts its box from the address nor writes it
        Given: a directory page whose box was declared query="q", then built again (a development reload) with the
              same box without query=
        When: the tab opens it at ?q=Ada, then types Grace
        Then: the box starts empty, and typing writes nothing to the address
        """
        route = "/t1in/rebuilt"

        def page(box):
            return ui.record(title="Directory", sections=[
                ui.section("Search", box, ui.table(InWork.people, columns=["name"], search=box))])

        declare.forget_built(route)
        page(ui.find("Search the directory", query="q")).build(Build(page="t1in_rebuilt", route=route))
        declare.forget_built(route)
        plain = ui.find("Search the directory")
        ctx = Build(page="t1in_rebuilt", route=route)
        page(plain).build(ctx)
        feed = plain.feed(ctx)

        async def steps(h):
            started = dict((await h.fields(State))["ui_found"])
            await (await h.send(State, "ui_find", feed=feed, text="Grace")).wait_all()
            return started, [str(one.payload) for one in h.events if str(one.name).endswith("_call_script")]

        started, scripts = _session(steps, f"{route}?q=Ada")
        self.assertEqual(started, {})
        self.assertFalse([one for one in scripts if "replaceState" in one], scripts)

    # -- m-1, m-2 -------------------------------------------------------------------------------------------------

    def test_06_1867_rows_the_server_dropped_after_the_page_drew_them_refuse_the_field(self):
        """
        Scenario 1.1867: a value sent for a row the state no longer holds is never dropped unsaid
        Given: a form over two server rows (a date, a number)
        When: the state loses its last row, and the form is sent with both rows' values and keys; the rows are put
              back and the form sent with a key under a slot that is no number; then sent as drawn
        Then: the first two mark the whole field "These rows changed..." and save nothing; the last saves both rows
        """
        ui.form(title="Rows", submit=InRows.save_rows, fields=[ui.field_rows("rows", InRows.rows)]).build(
            Build(page="t1in_rows", route="/t1in/rows"))
        sent = {"rows.0": "2026-01-02", "rows.0.__key": "d", "rows.1": "42", "rows.1.__key": "n"}

        async def steps(h):
            out = []
            await h.set_fields(InRows, rows=BOTH[:1])
            await (await h.send(InRows, "save_rows", values=sent)).wait_all()
            out.append(dict((await h.fields(State))["ui_invalid"]).get("InRows.save_rows|rows"))
            await h.set_fields(InRows, rows=BOTH)
            await (await h.send(InRows, "save_rows", values={**sent, "rows.x.__key": "d"})).wait_all()
            out.append(dict((await h.fields(State))["ui_invalid"]).get("InRows.save_rows|rows"))
            out.append(list(SAVED))
            await (await h.send(InRows, "save_rows", values=sent)).wait_all()
            return out

        self.assertEqual(_session(steps, "/t1in/rows"), [CHANGED, CHANGED, []])
        self.assertEqual(SAVED, [{"d": datetime.date(2026, 1, 2), "n": 42}])

    def test_07_1868_malformed_rows_in_a_live_form_are_refused_by_outcome(self):
        """
        Scenario 1.1868: a live form over a malformed rows list says nothing missing, logs it, and never raises
        Given: a form with missing=True over field_rows whose state holds a row keyed "a b" (not a key)
        When: the form starts and changes, then is sent
        Then: no change raises out of ui_form_live; no missing line is shown; the log names the form; the submit runs
              nothing and the person reads lex-app's sentence
        """
        ui.form(title="Broken", submit=InBroken.save_broken, missing=True,
                fields=[ui.field_rows("rows", InBroken.rows)]).build(Build(page="t1in_broken", route="/t1in/broken"))

        async def steps(h):
            await h.set_fields(InBroken, rows=[{"key": "a b", "kind": "text"}])
            await h.fill(InBroken.save_broken, {"rows.0": "", "rows.0.__key": "a b"}, start=True)
            await h.fill(InBroken.save_broken, {"rows.0": "x", "rows.0.__key": "a b"})
            missing = (await h.fields(State))["ui_missing"].get("InBroken.save_broken")
            await (await h.send(InBroken, "save_broken", values={"rows.0": "x", "rows.0.__key": "a b"})).wait_all()
            return missing, _toasts(h)

        with self.assertLogs("lex.lex_app.reflex.ui.handlers", level="ERROR") as logged:
            missing, toasts = _session(steps, "/t1in/broken")
        self.assertEqual(missing, [])
        self.assertTrue(any("InBroken.save_broken" in one and "missing" in one for one in logged.output),
                        logged.output)
        self.assertEqual(SENT, [])
        self.assertEqual(len(toasts), 1, toasts)

    # -- m-3, m-4 -------------------------------------------------------------------------------------------------

    def test_08_1869_one_change_runs_a_row_handler_at_most_once_per_row_up_to_max(self):
        """
        Scenario 1.1869: the bound on a row handler's runs per message is max=
        Given: an order whose lines (max=3) run line_changed
        When: one change fills all three lines; then one change holds four lines (one past max=)
        Then: the first runs the handler once per row, in the rows' order (0, 1, 2); the second runs nothing
        """
        ui.form(title="Lines", submit=InLines.order, fields=[
            ui.repeat("lines", [ui.field("item", on_change=InLines.line_changed)], max=3)]).build(
            Build(page="t1in_lines", route="/t1in/lines"))
        three = {f"lines.{n}.item": f"item {n}" for n in range(3)}

        async def steps(h):
            await h.fill(InLines.order, {}, start=True)
            await h.fill(InLines.order, three)
            ran = list(SEEN)
            await h.fill(InLines.order, {f"lines.{n}.item": f"other {n}" for n in range(4)})
            return ran

        self.assertEqual(_session(steps, "/t1in/lines"), [("line", 0), ("line", 1), ("line", 2)])
        self.assertEqual(len(SEEN), 3, "a message holding more rows than max= runs nothing")

    def test_09_1870_a_forms_button_marks_nothing_under_its_own_key(self):
        """
        Scenario 1.1870: a button beside the submit is not a form of its own: it marks nothing, under no key
        Given: an order form with a "Keep" button
        When: Keep runs with valid values
        Then: it reached its handler, and neither the submit's key nor the button's own is marked done or sent
        """
        ui.form(title="Order", submit=InButton.order, fields=[ui.field("item", required=True)],
                buttons=[ui.button("Keep", InButton.keep)]).build(Build(page="t1in_keep", route="/t1in/keep"))

        async def steps(h):
            await (await h.send(InButton, "keep", values={"item": "Paper"})).wait_all()
            return await h.fields(State)

        fields = _session(steps, "/t1in/keep")
        self.assertEqual(SAVED, [{"item": "Paper"}])
        for name in ("ui_done", "ui_sent"):
            for key in ("InButton.order", "InButton.keep"):
                with self.subTest(name=name, key=key):
                    self.assertFalse(dict(fields[name]).get(key))

    def test_10_1871_a_forms_button_sits_where_any_button_may(self):
        """
        Scenario 1.1871: a form's buttons= handler is shown by its declaration and placed as any button is
        Given: a process where a part failed to build as the app started (from then on a lex.ui handler no completed
               build has shown runs nowhere); a setup page whose locked second step holds a form with a "Keep" button
        When: an order form with a "Share" button is built and Share pressed; a handler no page shows is sent; and a
              form on another page puts the step's Keep handler in its buttons=, built after the setup page and before
        Then: Share runs; the handler no page shows runs nothing and the person is told why; the second placement of
              Keep is refused in both build orders
        """
        from lex.lex_app.reflex.ui import leave

        for target in (mock.patch.object(leave, "_UNKNOWN", {"part:broken"}), mock.patch.object(leave, "_SEEN", set())):
            target.start()
            self.addCleanup(target.stop)
        ui.form(title="Share", submit=InButton.form_send, fields=[ui.field("item")],
                buttons=[ui.button("Share", InButton.shared)]).build(Build(page="t1in_share", route="/t1in/share"))

        async def steps(h):
            await (await h.send(InButton, "shared", values={"item": "Paper"})).wait_all()
            shared = list(SAVED)
            await (await h.send(InButton, "stray", values={"item": "Paper"})).wait_all()
            return shared, _toasts(h)

        shared, toasts = _session(steps, "/t1in/share")
        self.assertEqual(shared, [{"item": "Paper"}], "the button its page shows ran")
        self.assertEqual(SAVED, shared, "the handler no page shows ran nothing")
        self.assertEqual(len(toasts), 1, toasts)

        def setup_page():
            return ui.record(title="Setup", sections=[ui.section("Work", ui.steps([
                ui.step("One", body=[ui.text("1")]),
                ui.step("Two", locked=InButton.why, body=[ui.fields([ui.field("a")], submit=InButton.step_send,
                                                                    buttons=[ui.button("Keep", InButton.kept)])])]))])

        def order_page():
            return ui.form(title="Order", submit=InButton.order_send, fields=[ui.field("a")],
                           buttons=[ui.button("Keep", InButton.kept)])

        for order in ("steps first", "form first"):
            with self.subTest(order=order):
                for route in ("/t1in/setup", "/t1in/order"):
                    declare.forget_built(route)
                    page_steps._STEPS.pop(route, None)
                builds = [(setup_page, "t1in_setup", "/t1in/setup"), (order_page, "t1in_order", "/t1in/order")]
                if order == "form first":
                    builds.reverse()
                with self.assertRaises(PageError):
                    for make, name, route in builds:
                        make().build(Build(page=name, route=route))

    # -- Re-review R1-1 -------------------------------------------------------------------------------------------

    def test_11_1872_a_step_clicked_before_the_search_reaches_the_address_keeps_the_visit(self):
        """
        Scenario 1.1872: the page's query= parameters never tell one visit from another; everything else still does
        Given: a tool page with a ui.find(query="q") box, a form with a file in its first step, a second step, and a
               third step that stays locked
        When: a file is staged, the form sent without a name, a section revealed; "Grace" is typed and the second step
              clicked before the box's script wrote q to the address (the click carries the address without q); the
              script then runs late (?step=two&q=Grace); the locked third step is clicked; then the address changes
              by another parameter than the step and the search
        Then: the step's address carries the server's search (q=Grace); the step move keeps the visit and all it holds;
              the locked step stays locked (its reason a toast, step two open); the other parameter's change is a new
              visit
        """
        box = ui.find("Search people", query="q")
        page_steps._STEPS.pop(WORK3, None)
        ctx = Build(page="t1in_work3", route=WORK3)
        work3_page(box).build(ctx)
        feed = box.feed(ctx)

        async def steps(h):
            taken, visit = await _held_by_the_visit(h, feed)
            await (await h.send(State, "ui_find", feed=feed, text="Grace")).wait_all()
            await (await h.send(State, "ui_step_open", step=1)).wait_all()      # sent from the address without q
            moved = [one.payload.get("path") for one in h.events if str(one.name).endswith("_redirect")][-1]
            await h.navigate(str(moved))
            await (await h.send(State, "ui_open", page=WORK3)).wait_all()
            held = _what_the_visit_holds(await h.fields(State), feed)
            await h.navigate(f"{WORK3}?step=two&q=Grace")                       # the script ran late
            await (await h.send(State, "ui_step_open", step=2)).wait_all()
            await h.navigate(f"{WORK3}?step=review&q=Grace")                    # asked for by the address too
            await (await h.send(State, "ui_open", page=WORK3)).wait_all()
            locked = (dict((await h.fields(State))["ui_steps"]).get(WORK3), _toasts(h))
            await h.navigate(f"{WORK3}?step=two&q=Grace&fund=7")
            await (await h.send(State, "ui_open", page=WORK3)).wait_all()
            return taken, visit, moved, held, locked, (await h.fields(State))["ui_visit"]

        taken, visit, moved, held, (step, toasts), other = _session(steps, WORK3)
        self.assertEqual(taken, 202)
        self.assertIn("q=Grace", moved, "the step's address carries the search the server holds, not the click's")
        self.assertEqual(held, (visit, ["marker"], "Enter a value.", ["notes.txt"], "Grace"),
                         "a step clicked before the search reached the address started a new visit")
        self.assertEqual(step, "two")
        self.assertIn("Finish the first two steps.", toasts)
        self.assertEqual(other, visit + 1, "a change of another parameter is a new visit")

    # -- Re-review R2-1 -------------------------------------------------------------------------------------------

    def test_12_1873_a_link_to_the_same_steps_page_with_another_search_is_followed_by_the_box(self):
        """
        Scenario 1.1873: on a steps page the address and the box agree: a link's other search wins, in the same visit
        Given: a tool page with a ui.find(query="q") box over a people table and steps; a steps page without a box
        When: the tab opens the tool page at ?q=Ada and a section is revealed; a link to the same page with q=Bob is
              followed; then ui.goto("?step=two") (no q in the address); then, on the page without a box, an address
              with a q is opened; then the desk page (a box, no steps) is opened at ?q=Ada and reconnects at ?q=Cy
        Then: the box holds Ada and its table searches Ada; after the link the box holds Bob, the table searches Bob and
              the visit is the same (the section still revealed); the address without q keeps Bob; on the page
              without a box, q is no search parameter: that address is a new visit; the desk's reconnect is the same
              visit and its box holds Cy
        """
        box = ui.find("Search people", query="q")
        WORK4 = "/t1in/work4"
        people = ui.table(InWork.people, columns=["name"], search=box)
        page_steps._STEPS.pop(WORK4, None)
        ctx = Build(page="t1in_work4", route=WORK4)
        ui.record(title="Work", sections=[
            ui.section("Search", box, people),
            ui.section("Steps", ui.steps([ui.step("One", body=[ui.text("1")]),
                                          ui.step("Two", body=[ui.text("2")])]))]).build(ctx)
        feed = box.feed(ctx)
        table = rows_table._CACHE_BY_TABLE[people]
        plain = "/t1in/plain-steps"
        page_steps._STEPS.pop(plain, None)
        ui.record(title="Plain", sections=[ui.section("Steps", ui.steps([
            ui.step("One", body=[ui.text("1")]), ui.step("Two", body=[ui.text("2")])]))]).build(
            Build(page="t1in_plain", route=plain))

        async def searched(h):
            return (await h.fields(State))["ui_visit"], dict((await h.fields(State))["ui_found"]).get(feed), \
                (await h._state(table)).query, list((await h.fields(State))["ui_revealed"])

        async def steps(h):
            await (await h.send(table, "open")).wait_all()
            opened = await searched(h)
            await h.set_fields(State, ui_revealed=["marker"])
            await h.navigate(f"{WORK4}?q=Bob")                                  # a link to the same page
            await (await h.send(State, "ui_open", page=WORK4)).wait_all()
            linked = await searched(h)
            await h.navigate(f"{WORK4}?step=two")                               # ui.goto("?step=two")
            await (await h.send(State, "ui_open", page=WORK4)).wait_all()
            kept = await searched(h)
            await h.navigate(plain)
            await (await h.send(State, "ui_open", page=plain)).wait_all()
            before = (await h.fields(State))["ui_visit"]
            await h.navigate(f"{plain}?q=x&step=two")
            await (await h.send(State, "ui_open", page=plain)).wait_all()
            forged = (before, (await h.fields(State))["ui_visit"])
            await h.navigate(f"{DESK}?q=Ada")
            await (await h.send(State, "ui_open", page=DESK)).wait_all()
            desk = (await h.fields(State))["ui_visit"]
            await h.navigate(f"{DESK}?q=Cy")
            await (await h.send(rx.State, "hydrate", _router_data={"sid": "socket-9"})).wait_all()
            await (await h.send(State, "ui_open", page=DESK, _router_data={"sid": "socket-9"})).wait_all()
            fields = await h.fields(State)
            return opened, linked, kept, forged, (desk, fields["ui_visit"], dict(fields["ui_found"]).get(desk_feed))

        desk_box = ui.find("Search the desk", query="q")
        desk_ctx = Build(page="t1in_desk", route=DESK)
        desk_page(desk_box).build(desk_ctx)
        desk_feed = desk_box.feed(desk_ctx)
        opened, linked, kept, (before, after), (desk, again, cy) = _session(steps, f"{WORK4}?q=Ada")
        visit = opened[0]
        self.assertEqual(opened[1:3], ("Ada", "Ada"))
        self.assertEqual(linked, (visit, "Bob", "Bob", ["marker"]), "the box follows the link's search, same visit")
        self.assertEqual(kept, (visit, "Bob", "Bob", ["marker"]), "an address without q keeps the box's text")
        self.assertEqual(after, before + 1, "on a page without a box, q is any other parameter")
        self.assertEqual((again, cy), (desk, "Cy"), "a reconnect at another search keeps the visit; the box follows")
