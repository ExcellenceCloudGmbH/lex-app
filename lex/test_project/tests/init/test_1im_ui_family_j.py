"""lex.ui family J: a repeat row's field that runs a handler, a form's second button, a form inside a step or a record
section, rows the server gives with a kind each, and a search box the address starts and parts follow.

Intent: a tool page walks the person through a live setup, per-item decisions and a confirmation on one page, saves
rows as a template without sending the form, edits fixed rows of different kinds in place, and opens a search from a
link. Written by hand each is a raw component with its own events and checks; lex.ui does it with the server deciding:
the browser sends the whole form and never names a row, a value reaches a handler only as its field (or the server's
row) reads it, a step that is locked refuses every handler and every drop of its form, a row's key that moved refuses
the rows, and a search's text is the server's. A regression runs a row handler for a row that did not change or with a
row a browser picked, marks a form sent from its second button, files a value under another row, lets a locked step's
form run or take a file, or shows a part whose search box or table the page does not hold.
Cluster 1im -- scenarios 1.1849-1.1861. Type: I (U for the build refusals).
Covers: lex/lex_app/reflex/ui/forms.py (Receives.live_row/aside, receive, LiveForm.rows, live_event, check of
field rows), lex/lex_app/reflex/ui/pages/forms.py (Repeat row on_change, live_of, form buttons=, ui.fields,
ui.field_rows), lex/lex_app/reflex/ui/handlers.py (marks), lex/lex_app/reflex/ui/uploads.py (a drop's step gate),
lex/lex_app/reflex/ui/pages/steps.py (gate_of), lex/lex_app/reflex/ui/pages/kinds.py (sections holding ui.fields, a
record section following a find), lex/lex_app/reflex/ui/pages/finds.py (query=, searching, found_in),
lex/lex_app/reflex/ui/state.py (ui_open from the address, ui_find writing it back), lex/ui.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1im_ui_family_j.py -v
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
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages import steps as page_steps
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
CREATED: list = []
SAVED: list = []
DECIDED: list = []
SENT: list = []
NUMBER = "Enter a number, such as 1250.50."
CHANGED = "These rows changed while you edited them. Check them and send again."


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab-im") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route.split("?")[0])).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


# -- G41: a row's field that runs a handler, a second button of a form ------------------------------------------

class ImRows(ui.State):
    """An order whose lines run a handler as they change, saved as a template beside the submit."""

    @ui.action
    def item_changed(self, row, values):
        SEEN.append(("item", row, [dict(one) for one in values["lines"]]))

    @ui.action
    def qty_changed(self, row, values):
        SEEN.append(("qty", row, values["lines"][row]["qty"]))

    @ui.action
    def order(self, values):
        CREATED.append(values)

    @ui.action
    def save_template(self, values):
        SAVED.append(values)

    @ui.action
    def refuse_template(self, values):
        raise ui.Refuse("No templates today.")

    @ui.action
    def only_values(self, values):
        return None

    @ui.action
    def two_values(self, key, values):
        return None

    @ui.job
    def slow(self, values):
        return None

    @ui.action
    def dialog_send(self, values):
        return None

    @ui.action
    def wizard_send(self, values):
        return None

    @ui.action
    def plain_send(self, values):
        return None

    @ui.action
    def aside_send(self, values):
        return None


ORDER = "/t1im/order"
ROW = {"customer": "", "lines.0.item": "", "lines.0.qty": ""}


def rows_form():
    return ui.form(title="Order", submit=ImRows.order, fields=[
        ui.field("customer", required=True),
        ui.repeat("lines", [ui.field("item", on_change=ImRows.item_changed),
                            ui.field("qty", kind="number", on_change=ImRows.qty_changed)], max=4)],
        buttons=[ui.button("Save as template", ImRows.save_template), ui.button("Refuse", ImRows.refuse_template)])


class ImFiles(ui.State):
    """A file the second button peeks at; the submit still takes it."""

    @ui.action
    def peek(self, values):
        SEEN.append(("peek", values["doc"].name, values["doc"].read()))

    @ui.action
    def take(self, values):
        CREATED.append(values["doc"].name)


FILES = "/t1im/file"


# -- G42 + G43: one tool page (a live setup, per-item decisions, a confirmation) ---------------------------------

class ImTool(ui.State):
    """A tool walked through in three steps on one page."""

    fund: str = ""
    note: str = ""
    read: str = ""
    decided: bool = False
    choices: list[dict] = [{"key": "jan", "label": "January statement", "kind": "choice",
                            "options": ["Accept", "Reject"], "required": True}]

    @rx.var
    def why_decide_waits(self) -> str:
        return "" if self.fund else "Set the tool up first."

    @rx.var
    def why_confirm_waits(self) -> str:
        return "" if self.decided else "Decide each statement first."

    @ui.action
    def fund_changed(self, values):
        self.note = f"Fund {values['fund']}"

    @ui.action
    def statements_read(self, values):
        self.read = ",".join(one.name for one in values["statements"])

    @ui.action
    def set_up(self, values):
        self.fund = values["fund"]
        return ui.goto("?step=decide")

    @ui.action
    def comment_changed(self, values):
        SEEN.append(("comment", values["comment"]))

    @ui.action
    def evidence_read(self, values):
        SEEN.append(("evidence", values["evidence"]))

    @ui.action
    def decide(self, values):
        DECIDED.append(values["choices"])
        self.decided = True

    @ui.action
    def keep_draft(self, values):
        SAVED.append(values["choices"])

    @ui.job
    def send(self):
        SENT.append(self.fund)


TOOL = "/t1im/tool"


def tool_page():
    return ui.record(title="Close the statements", sections=[ui.section("Work", ui.steps([
        ui.step("Set up", body=[
            ui.text("Choose the fund and drop the statements."),
            ui.fields([ui.field("fund", options=["North", "South"], required=True, on_change=ImTool.fund_changed),
                       ui.field("statements", kind="file", accept=[".txt"], max_files=3,
                                on_change=ImTool.statements_read)],
                      submit=ImTool.set_up, submit_label="Continue", missing=True)]),
        ui.step("Decide", body=[
            ui.fields([ui.field_rows("choices", ImTool.choices),
                       ui.field("comment", on_change=ImTool.comment_changed),
                       ui.field("evidence", kind="file", accept=[".txt"], on_change=ImTool.evidence_read)],
                      submit=ImTool.decide, buttons=[ui.button("Keep as draft", ImTool.keep_draft)])],
            locked=ImTool.why_decide_waits),
        ui.step("Confirm", body=[ui.button("Send", ImTool.send, confirm="Send the decisions?")],
                locked=ImTool.why_confirm_waits),
    ]))])


class ImDesk(ui.State):
    """A record page whose section holds a form."""

    region_note: str = ""

    @ui.action
    def region_changed(self, values):
        self.region_note = values["region"] or ""

    @ui.action
    def save_desk(self, values):
        CREATED.append(values)

    @ui.action
    def save_twice(self, values):
        return None

    @ui.action
    def per_item(self, values):
        return None

    def _summary(self):
        return ui.summary(ui.fact("Desk", "North"))

    @ui.job(confirm=ui.review("Send the desk", summary="_summary"))
    def reviewed(self, values):
        return None


DESK = "/t1im/desk"


class ImSteps(ui.State):
    """Steps of a closing, each with a value of its own kind."""

    steps: list[dict] = [
        {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31", "required": True},
        {"key": "basis", "label": "Basis", "kind": "choice", "options": ["Fair value", "Cost"], "value": "Cost"},
        {"key": "note", "label": "Note", "kind": "text"},
        {"key": "copies", "label": "Copies", "kind": "number", "value": 2},
        {"key": "final", "label": "Final", "kind": "bool"},
        {"key": "year", "label": "Year", "kind": "year"},
    ]
    other: list[dict] = []

    @ui.action
    def save_steps(self, values):
        SAVED.append(values["steps"])

    @ui.action
    def save_few(self, values):
        SAVED.append(values["steps"])

    @ui.action
    def name_changed(self, values):
        SEEN.append(("name", values["steps"]))

    @ui.action
    def save_live(self, values):
        SAVED.append(values)

    @ui.action
    def save_other(self, values):
        return None


class ImElsewhere(ui.State):
    steps: list[dict] = []


STEPS = "/t1im/steps"
GOOD = {"steps.0": "2026-06-30", "steps.0.__key": "valuation", "steps.1": "Fair value", "steps.1.__key": "basis",
        "steps.2": " ok ", "steps.2.__key": "note", "steps.3": "3", "steps.3.__key": "copies", "steps.4": "on",
        "steps.4.__key": "final", "steps.5": "2026", "steps.5.__key": "year"}


def steps_form():
    return ui.form(title="Close the quarter", submit=ImSteps.save_steps, fields=[ui.field_rows("steps", ImSteps.steps)])


# -- G44: a search box from the address, parts that follow it -------------------------------------------------

class ImFind(ui.State):
    @ui.rows
    def people(self, search):
        SEEN.append(("people", search))
        rows = [{"id": "1", "name": "Ada"}, {"id": "2", "name": "Grace"}]
        return [one for one in rows if search.lower() in one["name"].lower()]

    @ui.rows
    def orders(self):
        return [{"id": "7", "number": "Ada-7"}]


FIND_ROUTE = "/t1im/find"


class TestCluster01im_FamilyJ(SimpleTestCase):
    """Cluster 1im: lex.ui family J."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        for one in (SEEN, CREATED, SAVED, DECIDED, SENT):
            one.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    # -- G41 ------------------------------------------------------------------------------------------------------

    def test_01_1849_a_row_fields_handler_runs_for_the_rows_that_changed(self):
        """
        Scenario 1.1849: a ui.repeat row's field takes on_change=; the server works out which rows changed
        Given: an order form whose lines' item and qty run item_changed(row, values) and qty_changed(row, values)
        When: the form starts; row 0's item becomes Paper; only the customer changes; rows 1 (empty) and 2 (Ink, qty
              "x") arrive; row 0 is emptied; row 0 becomes Pen and row 2 Toner in one change
        Then: the start runs nothing; Paper runs item_changed(0); the customer runs nothing; row 2 runs item_changed and
              qty_changed with its place 1 (the empty row skipped) and qty None (not a number yet); the emptied row runs
              nothing; the last change runs item_changed(0) then item_changed(1), in the rows' order
        """
        text = _text(rows_form().build(Build(page="t1im_order", route=ORDER)))
        self.assertIn("ui_form_live", text)

        async def steps(h):
            await h.fill(ImRows.order, ROW, start=True)
            await h.fill(ImRows.order, {**ROW, "lines.0.item": "Paper"})
            await h.fill(ImRows.order, {**ROW, "customer": "Acme", "lines.0.item": "Paper"})
            three = {"customer": "Acme", "lines.0.item": "Paper", "lines.0.qty": "", "lines.1.item": "",
                     "lines.1.qty": "", "lines.2.item": "Ink", "lines.2.qty": "x"}
            await h.fill(ImRows.order, three)
            await h.fill(ImRows.order, {**three, "lines.0.item": ""})
            await h.fill(ImRows.order, {**three, "lines.0.item": "Pen", "lines.2.item": "Toner"})

        _session(steps, ORDER)
        self.assertEqual(SEEN, [
            ("item", 0, [{"item": "Paper", "qty": None}]),
            ("item", 1, [{"item": "Paper", "qty": None}, {"item": "Ink", "qty": None}]),
            ("qty", 1, None),
            ("item", 0, [{"item": "Pen", "qty": None}, {"item": "Toner", "qty": None}]),
            ("item", 1, [{"item": "Pen", "qty": None}, {"item": "Toner", "qty": None}]),
        ])

    def test_02_1850_a_row_handler_sent_straight_runs_only_for_a_row_the_values_hold(self):
        """
        Scenario 1.1850: a row handler's row is checked against the checked rows; its declaration is checked
        Given: the order form built
        When: item_changed is sent straight with row 5, "0; x", -1 and True (one row sent), then with row 0 and qty
              "two"; and a row's on_change= is declared taking only values, as the form's submit, and in a dialog
        Then: only the last runs, with qty None; each declaration is refused when its page is built, naming on_change=
        """
        rows_form().build(Build(page="t1im_order", route=ORDER))
        one = {"customer": "", "lines.0.item": "Pen", "lines.0.qty": "two"}

        async def steps(h):
            for row in (5, "0; x", -1, True):
                await (await h.send(ImRows, "item_changed", row=row, values=one)).wait_all()
            await (await h.send(ImRows, "item_changed", row=0, values=one)).wait_all()

        _session(steps, ORDER)
        self.assertEqual(SEEN, [("item", 0, [{"item": "Pen", "qty": None}])])
        for handler, why in ((ImRows.only_values, "values"), (ImRows.plain_send, "submit")):
            with self.subTest(why=why), self.assertRaisesRegex(PageError, "on_change="):
                ui.form(title="Wrong", submit=ImRows.plain_send, fields=[
                    ui.repeat("lines", [ui.field("item", on_change=handler)])]).build(
                    Build(page="t1im_wrong", route=f"/t1im/wrong-{why}"))
        dialog = ui.dialog("Lines", fields=[ui.repeat("lines", [ui.field("item", on_change=ImRows.item_changed)])],
                           submit=ImRows.dialog_send)
        with self.assertRaisesRegex(PageError, "on_change="):
            ui.record(title="D", sections=[ui.section("S", ui.button("Lines", opens=dialog))]).build(
                Build(page="t1im_dialog", route="/t1im/dialog"))

    def test_03_1851_a_forms_button_acts_on_what_it_holds_without_sending_it(self):
        """
        Scenario 1.1851: ui.form(buttons=[...]) runs its handler with the form's values, checked as a submit's
        Given: the order form with "Save as template" and a button whose handler refuses
        When: Save as template is sent with a valid order; with qty "two"; with no customer; valid again; then Refuse
        Then: the valid ones reach save_template with typed values; nothing is marked sent, done or refused for the
              form; "two" and the empty customer are marked at their fields (as the form shows them) and the handler
              does not run; the next valid press clears them; the refusal is a toast, never above the submit button
        """
        rows_form().build(Build(page="t1im_order", route=ORDER))
        valid = {"customer": "Acme", "lines.0.item": "Paper", "lines.0.qty": "2"}

        async def steps(h):
            await (await h.send(ImRows, "save_template", values=valid)).wait_all()
            first = await h.fields(State)
            await (await h.send(ImRows, "save_template", values={**valid, "lines.0.qty": "two"})).wait_all()
            wrong = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(ImRows, "save_template", values={**valid, "customer": ""})).wait_all()
            empty = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(ImRows, "save_template", values=valid)).wait_all()
            cleared = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(ImRows, "refuse_template", values=valid)).wait_all()
            return first, wrong, empty, cleared, await h.fields(State), _toasts(h)

        first, wrong, empty, cleared, after, toasts = _session(steps, ORDER)
        typed = {"customer": "Acme", "lines": [{"item": "Paper", "qty": 2}]}
        self.assertEqual(SAVED, [typed, typed])
        self.assertEqual(CREATED, [], "the form was never sent")
        for name in ("ui_done", "ui_sent", "ui_refused"):
            with self.subTest(name=name):
                self.assertFalse(first[name].get("ImRows.order"))
                self.assertFalse(after[name].get("ImRows.order"))
        self.assertEqual(wrong.get("ImRows.order|lines.0.qty"), NUMBER)
        self.assertEqual(empty.get("ImRows.order|customer"), "Enter a value.")
        self.assertEqual({k: v for k, v in cleared.items() if k.startswith("ImRows.")}, {})
        self.assertIn("No templates today.", toasts)

    def test_04_1852_a_forms_buttons_are_drawn_declared_rightly_and_leave_the_files(self):
        """
        Scenario 1.1852: the buttons are drawn beside the submit with the form's entries; wrong ones are refused
        Given: the order form; a form with a file field and a Peek button
        When: the form is built; buttons= is declared with a job, a handler taking (key, values), the submit itself, a
              button with confirm=, a link, and on a wizard; a file is dropped, Peek is pressed, then the form sent
        Then: two buttons send their handler what the form holds (RFDS's rfdsFormEntries), typed "button"; each wrong
              declaration is a PageError naming buttons=; Peek reads the staged file, which stays: the submit gets it
        """
        text = _text(rows_form().build(Build(page="t1im_order", route=ORDER)))
        self.assertEqual(text.count("data-lex-form-button"), 2)
        self.assertIn("rfdsFormEntries", text)
        self.assertIn("save_template", text)
        for given, why in (([ui.button("Go", ImRows.slow)], "job"), ([ui.button("Go", ImRows.two_values)], "key"),
                           ([ui.button("Go", ImRows.aside_send)], "submit"),
                           ([ui.button("Go", ImRows.only_values, confirm="Save it?")], "confirm"),
                           ([ui.link("Help", href="https://example.test/help")], "link")):
            with self.subTest(why=why), self.assertRaisesRegex(PageError, "buttons="):
                ui.form(title="Wrong", submit=ImRows.aside_send, fields=[ui.field("a")], buttons=given).build(
                    Build(page="t1im_wrongb", route=f"/t1im/wrongb-{why}"))
        with self.assertRaisesRegex(PageError, "buttons="):
            ui.form(title="Wizard", submit=ImRows.wizard_send, steps=[ui.step("A", fields=[ui.field("a")]),
                                                                       ui.step("B", fields=[ui.field("b")])],
                    buttons=[ui.button("Go", ImRows.only_values)]).build(Build(page="t1im_wiz", route="/t1im/wiz"))
        ui.form(title="File", submit=ImFiles.take, fields=[ui.field("doc", kind="file", accept=[".txt"])],
                buttons=[ui.button("Peek", ImFiles.peek)]).build(Build(page="t1im_file", route=FILES))

        async def steps(h):
            taken = await h.upload(ImFiles.take, "doc", {"a.txt": b"hi"})
            await (await h.send(ImFiles, "peek", values={})).wait_all()
            await (await h.send(ImFiles, "take", values={})).wait_all()
            return taken

        self.assertEqual(_session(steps, FILES), 202)
        self.assertEqual(SEEN, [("peek", "a.txt", b"hi")])
        self.assertEqual(CREATED, ["a.txt"], "the file stayed in its field for the submit")

    # -- G42 ------------------------------------------------------------------------------------------------------

    def test_05_1853_fields_in_a_step_are_live_and_take_files(self):
        """
        Scenario 1.1853: ui.fields in a ui.steps step: its fields run their handlers, a dropped file is read
        Given: the tool page; its first step holds ui.fields (fund with on_change=, statements read as dropped,
               missing=True, submit "Continue")
        When: the page is built; the form starts empty; the fund becomes North; a statement is dropped; the form is sent
        Then: the step's body holds the form (its live event, its drop zone, its Continue button); "Still missing"
              names the fund, then nothing; fund_changed and statements_read set the note and what was read; the
              submit took the fund and moves on to ?step=decide
        """
        page_steps._STEPS.pop(TOOL, None)
        text = _text(tool_page().build(Build(page="t1im_tool", route=TOOL)))
        for piece in ('"data-lex-step":"set-up"', "ui_form_live", "lex-upload-", "Continue", "data-lex-fields"):
            with self.subTest(piece=piece):
                self.assertIn(piece, text)

        async def steps(h):
            await h.fill(ImTool.set_up, {"fund": ""}, start=True)
            missing = [(await h.fields(State))["ui_missing"].get("ImTool.set_up")]
            await h.fill(ImTool.set_up, {"fund": "North"})
            missing.append((await h.fields(State))["ui_missing"].get("ImTool.set_up"))
            taken = await h.upload(ImTool.set_up, "statements", {"jan.txt": b"1"})
            await h.fill(ImTool.set_up, {"fund": "North"})
            await (await h.send(ImTool, "set_up", values={"fund": "North"})).wait_all()
            gotos = [one.path for one in h.results if isinstance(one, results.Goto)]
            return missing, taken, await h.fields(ImTool), gotos

        missing, taken, tool, gotos = _session(steps, TOOL)
        self.assertEqual(missing, [["fund"], []])
        self.assertEqual(taken, 202)
        self.assertEqual((tool["note"], tool["read"], tool["fund"]), ("Fund North", "jan.txt", "North"))
        self.assertIn("?step=decide", gotos)

    def test_06_1854_a_locked_steps_form_refuses_its_handlers_and_its_drops(self):
        """
        Scenario 1.1854: family D's step gate holds for a ui.fields in a step
        Given: the tool page; its Decide step is locked until the fund is set ("Set the tool up first.")
        When: while locked, a file is dropped on its evidence field, its submit and its second button are sent, its
              comment changes; then the tool is set up and the same is done again
        Then: while locked the drop is refused at the field with the step's reason and nothing is staged, the submit and
              the button run nothing (the reason is a toast), the comment's handler runs nothing; once open the drop is
              taken and read, the decision is saved per row and the draft too
        """
        page_steps._STEPS.pop(TOOL, None)
        tool_page().build(Build(page="t1im_tool", route=TOOL))
        sent = {"choices.0": "Accept", "choices.0.__key": "jan", "comment": "", "evidence__files": ""}

        async def steps(h):
            await h.fill(ImTool.decide, {"comment": ""}, start=True)
            refused = await h.upload(ImTool.decide, "evidence", {"proof.txt": b"p"})
            state = await h.fields(State)
            locked = (state["ui_invalid"].get("ImTool.decide|evidence"),
                      state["ui_uploads"].get(f"{__name__}.ImTool.decide|evidence"))
            await (await h.send(ImTool, "decide", values=sent)).wait_all()
            await (await h.send(ImTool, "keep_draft", values=sent)).wait_all()
            await h.fill(ImTool.decide, {"comment": "why"})
            seen_locked, toasts = list(SEEN), _toasts(h)
            await (await h.send(ImTool, "set_up", values={"fund": "North"})).wait_all()
            taken = await h.upload(ImTool.decide, "evidence", {"proof.txt": b"p"})
            await h.fill(ImTool.decide, {"comment": "why"})
            await (await h.send(ImTool, "keep_draft", values=sent)).wait_all()
            await (await h.send(ImTool, "decide", values=sent)).wait_all()
            return refused, locked, seen_locked, toasts, taken

        refused, locked, seen_locked, toasts, taken = _session(steps, TOOL)
        self.assertEqual(locked, ("Set the tool up first.", None), "refused at the field, nothing staged")
        self.assertEqual(seen_locked, [])
        self.assertGreaterEqual(toasts.count("Set the tool up first."), 3, toasts)
        self.assertEqual(taken, 202)
        self.assertEqual([one[0] for one in SEEN], ["evidence"], "read once dropped; the comment ran with it unchanged")
        self.assertEqual(SAVED, [{"jan": "Accept"}])
        self.assertEqual(DECIDED, [{"jan": "Accept"}])

    def test_07_1855_fields_in_a_record_section_and_where_they_are_refused(self):
        """
        Scenario 1.1855: ui.fields in a record page's section; declared wrongly it is refused
        Given: a record page whose Details section holds a text and ui.fields (region with on_change=, a required name,
               missing=True, submit_label="Save")
        When: it is built; the region becomes South; the form is sent without, then with a name; and ui.fields is
              declared without a submit, with a reviewed job, with a key twice, inside ui.each and in a dialog's body
        Then: the section holds the live form with its "Save" button and its missing line; region_changed ran; the
              name is marked, then the values reach save_desk; each wrong declaration is refused (TypeError when written,
              PageError when built)
        """
        page = ui.record(title="Desk", sections=[ui.section("Details", ui.text("Where the desk sits."), ui.fields(
            [ui.field("region", options=["North", "South"], on_change=ImDesk.region_changed),
             ui.field("name", required=True)], submit=ImDesk.save_desk, submit_label="Save", missing=True))])
        text = _text(page.build(Build(page="t1im_desk", route=DESK)))
        for piece in ("data-lex-fields", "data-lex-missing", "ui_form_live", '"Save"'):
            with self.subTest(piece=piece):
                self.assertIn(piece, text)

        async def steps(h):
            await h.fill(ImDesk.save_desk, {"region": "", "name": ""}, start=True)
            await h.fill(ImDesk.save_desk, {"region": "South", "name": ""})
            await (await h.send(ImDesk, "save_desk", values={"region": "South", "name": ""})).wait_all()
            marked = (await h.fields(State))["ui_invalid"].get("ImDesk.save_desk|name")
            await (await h.send(ImDesk, "save_desk", values={"region": "South", "name": "Desk 4"})).wait_all()
            return marked, (await h.fields(ImDesk))["region_note"]

        marked, note = _session(steps, DESK)
        self.assertEqual((marked, note), ("Enter a value.", "South"))
        self.assertEqual(CREATED, [{"region": "South", "name": "Desk 4"}])
        with self.assertRaisesRegex(TypeError, "submit="):
            ui.fields([ui.field("a")])
        with self.assertRaisesRegex(TypeError, "review"):
            ui.fields([ui.field("a")], submit=ImDesk.reviewed)
        wrong = {
            "twice": ui.section("S", ui.fields([ui.field("a"), ui.field("a")], submit=ImDesk.save_twice)),
            "each": ui.section("S", ui.each(ImTool.choices, lambda item: ui.fields([ui.field("a")],
                                                                                    submit=ImDesk.per_item))),
        }
        for why, section in wrong.items():
            with self.subTest(why=why), self.assertRaises(PageError):
                ui.record(title="W", sections=[section]).build(Build(page="t1im_w", route=f"/t1im/w-{why}"))
        dialog = ui.dialog("D", ui.fields([ui.field("a")], submit=ImDesk.per_item))
        with self.assertRaises(PageError):
            ui.record(title="W", sections=[ui.section("S", ui.button("Open", opens=dialog))]).build(
                Build(page="t1im_wd", route="/t1im/w-dialog"))

    # -- G43 ------------------------------------------------------------------------------------------------------

    def test_08_1856_rows_the_server_gives_are_edited_in_place_and_checked_per_row(self):
        """
        Scenario 1.1856: ui.field_rows draws each server row as its own input and checks each by its own kind
        Given: a form whose field_rows("steps", ImSteps.steps) holds a date, a choice, a text, a number, a box, a year
        When: it is built; the form is sent with a value for each row (and a name no row has); then with the required
              date empty, an option not offered and a number written as a word
        Then: 20 slots are drawn, each with the row's key beside its value; the handler receives {key: typed value} in
              the rows' order and nothing for the unknown name; the wrong values are marked at their rows and the
              handler does not run
        """
        text = _text(steps_form().build(Build(page="t1im_steps", route=STEPS)))
        self.assertIn('"data-lex-field-rows":"steps"', text)
        for name in ("steps.0", "steps.0.__key", "steps.19", "steps.19.__key"):
            with self.subTest(name=name):
                self.assertIn(f'"{name}"', text)
        self.assertNotIn('"steps.20"', text)

        async def steps(h):
            await (await h.send(ImSteps, "save_steps", values={**GOOD, "steps.9": "x"})).wait_all()
            bad = {**GOOD, "steps.0": "", "steps.1": "Other", "steps.3": "three"}
            await (await h.send(ImSteps, "save_steps", values=bad)).wait_all()
            return dict((await h.fields(State))["ui_invalid"])

        invalid = _session(steps, STEPS)
        self.assertEqual(SAVED, [{"valuation": datetime.date(2026, 6, 30), "basis": "Fair value", "note": "ok",
                                  "copies": 3, "final": True, "year": 2026}])
        self.assertEqual(list(SAVED[0]), ["valuation", "basis", "note", "copies", "final", "year"])
        self.assertEqual(invalid.get("ImSteps.save_steps|steps.0"), "Enter a value.")
        self.assertEqual(invalid.get("ImSteps.save_steps|steps.1"), "Choose one of the options.")
        self.assertEqual(invalid.get("ImSteps.save_steps|steps.3"), NUMBER)

    def test_09_1857_rows_that_moved_or_are_malformed_are_never_filed_under_another_row(self):
        """
        Scenario 1.1857: the server's rows decide; a key that moved refuses the rows; a malformed list fails closed
        Given: the closing form built
        When: the form is sent with the first two keys swapped; with a key missing; the state's rows are changed to
              hold a key with a space, a kind "file", a key twice, and more rows than max=; and field_rows is declared
              over another state's field, over a plain list, with max=51, and inside a ui.repeat
        Then: a moved or missing key marks the whole field ("These rows changed...") and nothing is saved; each
              malformed list keeps the handler from running with lex-app's sentence as a toast; each wrong declaration
              is refused
        """
        steps_form().build(Build(page="t1im_steps", route=STEPS))
        ui.form(title="Few", submit=ImSteps.save_few, fields=[ui.field_rows("steps", ImSteps.steps, max=2)]).build(
            Build(page="t1im_few", route="/t1im/few"))
        swapped = {**GOOD, "steps.0.__key": "basis", "steps.1.__key": "valuation"}
        missing = {key: value for key, value in GOOD.items() if key != "steps.5.__key"}
        row = {"label": "A", "kind": "text"}

        async def steps(h):
            out = []
            for sent in (swapped, missing):
                await (await h.send(ImSteps, "save_steps", values=sent)).wait_all()
                out.append(dict((await h.fields(State))["ui_invalid"]).get("ImSteps.save_steps|steps"))
            for rows in ([{**row, "key": "a b"}], [{**row, "key": "a", "kind": "file"}],
                         [{**row, "key": "a"}, {**row, "key": "a"}]):
                await h.set_fields(ImSteps, steps=rows)
                await (await h.send(ImSteps, "save_steps", values={"steps.0": "x", "steps.0.__key": "a"})).wait_all()
            await h.set_fields(ImSteps, steps=[{**row, "key": f"k{n}"} for n in range(3)])
            await (await h.send(ImSteps, "save_few", values={"steps.0": "x", "steps.0.__key": "k0"})).wait_all()
            return out, _toasts(h)

        out, toasts = _session(steps, STEPS)
        self.assertEqual(out, [CHANGED, CHANGED])
        self.assertEqual(SAVED, [])
        self.assertEqual(len(toasts), 4, toasts)
        for wrong, error in ((lambda: ui.field_rows("steps", ["a"]), TypeError),
                             (lambda: ui.field_rows("steps", ImSteps.steps, max=51), TypeError)):
            with self.assertRaises(error):
                wrong()
        for fields, why in (([ui.field_rows("steps", ImElsewhere.steps)], "state"),
                            ([ui.repeat("lines", [ui.field_rows("steps", ImSteps.steps)])], "repeat")):
            with self.subTest(why=why), self.assertRaises(PageError):
                ui.form(title="W", submit=ImSteps.save_other, fields=fields).build(
                    Build(page="t1im_ws", route=f"/t1im/ws-{why}"))

    def test_10_1858_a_setup_decisions_and_a_confirmation_are_one_page(self):
        """
        Scenario 1.1858: a live setup, per-item decisions and a confirmation walk through one lex.ui page
        Given: the tool page; its Confirm step (a button that asks first) is locked until the decisions are saved
        When: Send is pressed before the decisions; the tool is set up, the statement decided, Send pressed again
        Then: the page holds two forms (one per step), the rows' slot and the question; the early Send runs nothing and
              says why; after the decisions the job runs for the fund chosen in the setup
        """
        page_steps._STEPS.pop(TOOL, None)
        text = _text(tool_page().build(Build(page="t1im_tool", route=TOOL)))
        self.assertEqual(text.count("data-lex-fields"), 2)
        self.assertIn('"choices.0"', text)
        self.assertIn("Send the decisions?", text)

        async def steps(h):
            await (await h.send(ImTool, "send")).wait_all()
            early = list(SENT), _toasts(h)
            await (await h.send(ImTool, "set_up", values={"fund": "South"})).wait_all()
            await (await h.send(ImTool, "decide", values={"choices.0": "Reject", "choices.0.__key": "jan",
                                                          "comment": ""})).wait_all()
            await (await h.send(ImTool, "send")).wait_all()
            for _ in range(100):
                if SENT:
                    break
                await asyncio.sleep(0.02)
            return early

        (sent_early, toasts) = _session(steps, TOOL)
        self.assertEqual(sent_early, [])
        self.assertIn("Decide each statement first.", toasts)
        self.assertEqual(DECIDED, [{"jan": "Reject"}])
        self.assertEqual(SENT, ["South"])

    # -- G44 ------------------------------------------------------------------------------------------------------

    def test_11_1859_a_search_box_starts_from_the_address_and_writes_it_back(self):
        """
        Scenario 1.1859: ui.find(query="q") takes ?q= from the address the page opened on
        Given: a directory page with FIND = ui.find("Search people", query="q") over a people table
        When: the tab opens /t1im/find?q=Ada; the person types Grace; a new visit opens the page without q; then with a
              300-character q
        Then: the box holds "Ada" and the table searched with it (its handler asked for "Ada"); typing writes q=Grace
              back to the address by a script; the visit without q starts empty; the long text is cut to 200
        """
        box = ui.find("Search people", query="q")
        people = ui.table(ImFind.people, columns=["name"], search=box)
        ctx = Build(page="t1im_find", route=FIND_ROUTE)
        text = _text(ui.record(title="Directory", sections=[ui.section("Search", box),
                                                             ui.section("People", people)]).build(ctx))
        self.assertIn("ui_find", text)
        feed = box.feed(ctx)
        table = rows_table._CACHE_BY_TABLE[people]
        with self.assertRaises(TypeError):
            ui.find("Search", query="not a name")

        async def steps(h):
            await (await h.send(table, "open")).wait_all()
            started = (dict((await h.fields(State))["ui_found"]), (await h._state(table)).query)
            await (await h.send(State, "ui_find", feed=feed, text="Grace")).wait_all()
            scripts = [str(one.payload) for one in h.events if one.name.endswith("_call_script")]
            await h.navigate(FIND_ROUTE)
            await (await h.send(State, "ui_open", page=FIND_ROUTE)).wait_all()
            plain = dict((await h.fields(State))["ui_found"])
            await h.navigate(f"{FIND_ROUTE}?q={'x' * 300}")
            await (await h.send(State, "ui_open", page=FIND_ROUTE)).wait_all()
            long = dict((await h.fields(State))["ui_found"]).get(feed, "")
            return started, scripts, plain, long

        started, scripts, plain, long = _session(steps, f"{FIND_ROUTE}?q=Ada")
        self.assertEqual(started, ({feed: "Ada"}, "Ada"))
        self.assertIn(("people", "Ada"), SEEN)
        self.assertTrue(any("Grace" in one and '"q"' in one for one in scripts), scripts)
        self.assertEqual(plain, {})
        self.assertEqual(len(long), 200)

    def test_12_1860_parts_follow_the_search_box(self):
        """
        Scenario 1.1860: visible=FIND.searching and visible=FIND.found_in(State.rows)
        Given: a record page: the box alone, a hint shown while it holds text, a People section shown once its table
               has a match; and a dashboard part following found_in
        When: the pages are built; a part follows a box the page does not show; found_in names a table the box does not
              search, or one built after the part; a tab of a tabbed record follows the box
        Then: the hint is drawn while the box's text is not empty; the People section (and its entry) is mounted while
              the box holds text and drawn once its table counts rows; each wrong one is refused when built
        """
        box = ui.find("Search the directory")
        people = ui.table(ImFind.people, columns=["name"], search=box)
        page = ui.record(title="Directory", sections=[
            ui.section("Search", box, ui.note("Type a name.", visible=box.searching)),
            ui.section("People", people, visible=box.found_in(ImFind.people))])
        ctx = Build(page="t1im_follow", route="/t1im/follow")
        text = _text(page.build(ctx))
        feed = box.feed(ctx)
        self.assertIn(feed, text)
        self.assertIn("total_rows", text)
        self.assertIn('"contents"', text, "the section is mounted while hidden, so its table searches")
        lone = ui.find("Search alone")
        orders = ui.table(ImFind.orders, columns=["number"])
        later = ui.find("Search later")
        wrong = {
            "no box": [ui.section("A", ui.text("x", visible=lone.searching))],
            "not searched": [ui.section("S", box), ui.section("O", orders, visible=box.found_in(ImFind.orders))],
            "built after": [ui.section("S", later, ui.text("x", visible=later.found_in(ImFind.people))),
                            ui.section("P", ui.table(ImFind.people, columns=["name"], search=later))],
        }
        for why, sections in wrong.items():
            with self.subTest(why=why), self.assertRaises(PageError):
                ui.record(title="W", sections=sections).build(Build(page="t1im_wf", route=f"/t1im/wf-{why}"))
        with self.assertRaises(PageError):
            ui.record(title="T", tabs=True, sections=[ui.section("S", box), ui.section(
                "P", ui.table(ImFind.people, columns=["name"], search=box), visible=box.searching)]).build(
                Build(page="t1im_tabs", route="/t1im/tabs"))
        with self.assertRaises(TypeError):
            box.found_in("people")

    def test_13_1861_server_rows_in_a_live_form(self):
        """
        Scenario 1.1861: ui.field_rows in a live form: still missing, and a live handler's rows read per row
        Given: a form with missing=True, field_rows over the closing rows and a name with on_change=
        When: the form starts with the required date empty; then the date is filled, copies is "three" and the name
              changes
        Then: "Still missing" names the rows' field, then nothing; the live handler receives the rows with the bad
              number empty (None) and every other row as typed
        """
        ui.form(title="Live", submit=ImSteps.save_live, missing=True, fields=[
            ui.field_rows("steps", ImSteps.steps), ui.field("name", on_change=ImSteps.name_changed)]).build(
            Build(page="t1im_live", route="/t1im/live"))
        start = {**GOOD, "steps.0": "", "name": ""}

        async def steps(h):
            await h.fill(ImSteps.save_live, start, start=True)
            first = (await h.fields(State))["ui_missing"].get("ImSteps.save_live")
            await h.fill(ImSteps.save_live, {**GOOD, "steps.3": "three", "name": "Q1"})
            return first, (await h.fields(State))["ui_missing"].get("ImSteps.save_live")

        first, then = _session(steps, "/t1im/live")
        self.assertEqual((first, then), (["steps"], []))
        self.assertEqual(SEEN, [("name", {"valuation": datetime.date(2026, 6, 30), "basis": "Fair value",
                                          "note": "ok", "copies": None, "final": True, "year": 2026})])
