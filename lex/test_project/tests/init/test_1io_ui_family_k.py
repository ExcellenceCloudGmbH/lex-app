"""lex.ui family K: a job's bar where the page places it, an item of several parts, rows with more than one input, a
button that is the item's value, and a search that says it found nothing.

Intent: a tool page shows the progress of a job another handler started (a load, a field, a job handing on), lets the
person decide per item with a tick, the item's lines, a choice and a button, edits server rows each with its status,
its buttons and its findings beside the input -- some rows hidden by a filter -- shows a value as the large button
that changes it, and says "nothing found" where a search found nothing. Written by hand each is a raw component with
its own events and checks; lex.ui draws them with the server deciding: the bar follows the tab's own run (a reload
draws it again, Stop stops only that tab's run), a key an item's button hands on is checked against the items the
state holds now, a hidden row is still saved and checked by its kind (its problem named where it shows), the one
dialog opens for the item pressed only. A regression runs an item's handler for an item that is gone, drops or
skips a hidden row's value, files a problem nobody can see, shows a blank button, or loses the bar of a job the
page did not start from a button.
Cluster 1io -- scenarios 1.1874-1.1883. Type: I (U for the build refusals).
Covers: lex/lex_app/reflex/ui/pages/jobparts.py (ui.job_progress), lex/lex_app/reflex/ui/pages/forms.py
(job_progress label=, FieldRows beside=/hidden, the moved-key hint), lex/lex_app/reflex/ui/forms.py (server_rows
hidden, _field_rows hidden problems), lex/lex_app/reflex/ui/pages/vocab.py (ui.each groups, item_parts, a keyed
button, a value button), lex/lex_app/reflex/ui/picks.py (hold_key, key_checked), lex/lex_app/reflex/ui/handlers.py
(the key check of actions and jobs), lex/lex_app/reflex/ui/pages/finds.py (found_in otherwise=),
lex/lex_app/reflex/ui/pages/kinds.py (a record section's "nothing found"), lex/lex_app/reflex/ui/pages/tables.py and
table_parts.py (show= buttons, column tag=), lex/ui.py.
Run: python -m lex pytest lex/test_project/tests/init/test_1io_ui_family_k.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import re
import threading
import time

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, results, review, runs, testing, workspace
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

GO = threading.Event()
SEEN: list = []
SAVED: list = []
CHECKED: list = []
GONE = "This item is no longer here."


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab-io") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route.split("?")[0])).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


async def _until(h, state, test, seconds=5.0):
    deadline = time.monotonic() + seconds
    while True:
        fields = await h.fields(state)
        if test(fields) or time.monotonic() > deadline:
            return fields
        await asyncio.sleep(0.02)


# -- G45: a job's bar where the page places it ------------------------------------------------------------------

class KoBar(ui.State):
    """A page whose load-like action hands on to a job: no button of the job's own."""

    prepared: bool = False

    @ui.action
    def begin(self):
        return KoBar.prepare

    @ui.job
    def prepare(self):
        yield ui.progress(0.25, "Part 1 of 4")
        for _ in range(3000):
            if GO.is_set():
                break
            time.sleep(0.01)
            yield ui.progress(0.25, "Part 1 of 4")
        self.prepared = True

    @ui.job
    def quiet(self):
        time.sleep(0.01)

    @ui.action
    def tick(self):
        return None

    @ui.rows
    def items(self):
        return [{"id": "1"}]

    @ui.queue(rows="items")
    def each_item(self, row):
        return None


BAR = "/t1io/bar"


def bar_page():
    return ui.record(title="Today", sections=[ui.section("Preparing", ui.job_progress(KoBar.prepare,
                                                                                         label="Preparing the day"))])


# -- G46: an item of several parts ---------------------------------------------------------------------------------

class KoItems(ui.State):
    """Documents decided one by one: a tick, the item's lines, a choice, buttons."""

    documents: list[dict] = [
        {"id": "a", "name": "Lease", "keep": True, "owner": "ops",
         "lines": [{"tone": "warning", "text": "No date."}, {"tone": "success", "text": "Signed."}]},
        {"id": "b", "name": "Invoice", "keep": False, "owner": "", "lines": []},
    ]
    others: list[dict] = [{"id": "z"}]

    @ui.action
    def keep(self, key, value):
        SEEN.append(("keep", key, value))

    @ui.action
    def owner(self, key, value):
        SEEN.append(("owner", key, value))

    @ui.action
    def open_document(self, key):
        SEEN.append(("open", key))

    @ui.job
    def archive(self, key):
        SEEN.append(("archive", key))

    @ui.action
    def note(self, key, values):
        SEEN.append(("note", key, values["text"]))

    @ui.action
    def both_lists(self, key):
        return None


ITEMS = "/t1io/items"
OWNERS = {"ops": "Operations", "legal": "Legal"}


def items_page():
    return ui.record(title="Decide", sections=[ui.section("Documents", ui.each(KoItems.documents, lambda doc: [
        ui.pick("Keep", KoItems.keep, value=doc["keep"]),
        ui.messages(doc["lines"]),
        ui.pick("Owner", KoItems.owner, value=doc["owner"], options=OWNERS),
        ui.button("Open", KoItems.open_document, doc["id"]),
        ui.button("Archive", KoItems.archive, doc["id"], confirm="Archive this document?"),
        ui.button("Note", KoItems.note, doc["id"], ask=[ui.field("text")]),
    ], key="id"))])


# -- G47: rows with more than one input ------------------------------------------------------------------------------

class KoRows(ui.State):
    """The steps of a closing: each row's input, its state, a reminder and its findings with an Accept each."""

    steps: list[dict] = [
        {"key": "valuation", "label": "Valuation date", "kind": "date", "value": "2026-03-31", "state": "open",
         "findings": [{"id": "f1", "text": "Date after the period."}]},
        {"key": "copies", "label": "Copies", "kind": "number", "value": 2, "state": "done", "hidden": True,
         "findings": []},
    ]

    @ui.action
    def save(self, values):
        SAVED.append(values["steps"])

    @ui.action
    def remind(self, key):
        SEEN.append(("remind", key))

    @ui.action
    def accept(self, key, finding):
        SEEN.append(("accept", key, finding))

    @ui.action
    def only_open(self):
        self.steps = [{**row, "hidden": row["state"] != "open"} for row in self.steps]


ROWS = "/t1io/rows"
STATES = {"open": "info", "done": "success"}


def rows_form():
    return ui.form(title="Close the quarter", submit=KoRows.save, fields=[ui.field_rows(
        "steps", KoRows.steps, beside=lambda row: [
            ui.status(row["state"], tones=STATES),
            ui.button("Remind", KoRows.remind, row["key"]),
            ui.each(row["findings"], lambda finding: [ui.text(finding["text"]),
                                                      ui.button("Accept", KoRows.accept, row["key"], finding["id"])]),
        ])], actions=[ui.button("Only open steps", KoRows.only_open)])


# -- G48: a button that is the item's value -------------------------------------------------------------------------

class KoChoose(ui.State):
    """Each line's region is the button that changes it."""

    lines: list[dict] = [{"id": "a", "region": "North"}, {"id": "b", "region": ""}]

    @ui.action
    def may_choose(self, key):
        CHECKED.append(key)

    @ui.action
    def choose(self, key, values):
        self.lines = [{**one, "region": values["region"]} if one["id"] == key else one for one in self.lines]

    @ui.action
    def drop(self, key):
        return None

    @ui.action
    def choose_cell(self, key, values):
        return None

    @ui.rows
    def table_lines(self):
        return [dict(one) for one in self.lines]


CHOOSE = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                   submit=KoChoose.choose, check=KoChoose.may_choose)
#: A table's cell button opens a dialog of its own: CHOOSE's submit belongs to the keyed list (review K-2).
CHOOSE_CELL = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                        submit=KoChoose.choose_cell, check=KoChoose.may_choose)
CHOICES = "/t1io/choose"


def _ident(text: str) -> str:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "the button opens its dialog through State.ui_dialog"
    return found[0]


# -- G49: "nothing found", and a tag in a cell ----------------------------------------------------------------------

class KoFind(ui.State):
    @ui.rows
    def people(self, search):
        rows = [{"id": "1", "name": "Ada", "records": "3 records"}, {"id": "2", "name": "Grace", "records": ""}]
        return [one for one in rows if search.lower() in one["name"].lower()]

    @ui.rows
    def tagged(self):
        return [{"id": "1", "name": "Ada", "records": "3 records", "city": "Leeds", "kind": "Person"}]


FINDING = "/t1io/find"
NOBODY = "No one matches “{text}”."


# -- review K: a value button's dialog without check=, a keyed handler placed elsewhere, a rebuilt page -------------

class KoPlain(ui.State):
    """Lines whose region is the button opening a dialog with no check= of the project's."""

    lines: list[dict] = [{"id": "a", "region": "North"}, {"id": "b", "region": ""}]

    @ui.action
    def set_region(self, key, values):
        SEEN.append(("set_region", key, values["region"]))

    @ui.action
    def remove(self, key):
        SEEN.append(("remove", key))

    @ui.action
    def archive(self, key):
        SEEN.append(("archive", key))

    @ui.action
    def relabel(self, key, values):
        return None

    @ui.action
    def forgotten(self, key):
        SEEN.append(("forgotten", key))


PLAIN_DIALOG = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                         submit=KoPlain.set_region)
RELABEL = ui.dialog("Relabel", fields=[ui.field("region")], submit=KoPlain.relabel)


class KoCells(ui.State):
    """A table whose region cell is the button opening a dialog with no check= of the project's."""

    lines: list[dict] = [{"id": "a", "region": "North"}, {"id": "b", "region": ""}]

    @ui.rows
    def table_lines(self):
        return [dict(one) for one in self.lines]

    @ui.action
    def pick_region(self, key, values):
        SEEN.append(("pick_region", key, values["region"]))


class KoCodes(ui.State):
    """A table keyed by another field than id, its region cell the button opening a dialog with no check=."""

    @ui.rows
    def code_lines(self):
        return [{"code": "N-1", "region": "North", "again": ""}, {"code": "S-2", "region": "", "again": ""}]

    @ui.action
    def pick_by_code(self, code, values):
        SEEN.append(("pick_by_code", code, values["region"]))

    @ui.action
    def pick_by_id(self, code, values):
        SEEN.append(("pick_by_id", code, values["region"]))


BY_CODE = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                    submit=KoCodes.pick_by_code)
BY_ID = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                  submit=KoCodes.pick_by_id)


CELL_DIALOG = ui.dialog("Choose a region", fields=[ui.field("region", options=["North", "South"], required=True)],
                        submit=KoCells.pick_region)


def keyed_lines(handler, route, key="id"):
    return ui.record(title="Lines", sections=[ui.section("Lines", ui.each(
        KoPlain.lines, lambda line: ui.button("Go", handler, line["id"]), key=key))]).build(
        Build(page="t1io_lines", route=route))


class TestCluster01io_FamilyK(SimpleTestCase):
    """Cluster 1io: lex.ui family K."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        GO.clear()
        for one in (SEEN, SAVED, CHECKED):
            one.clear()

    # -- G45 ------------------------------------------------------------------------------------------------------

    def test_01_1874_a_jobs_bar_follows_the_run_another_handler_started(self):
        """
        Scenario 1.1874: ui.job_progress shows a job another handler hands on to, for the tab that runs it
        Given: a page whose only part for KoBar.prepare is ui.job_progress(label="Preparing the day"); an action hands
               on to the job (no button of the job's own)
        When: the action runs; the page is reloaded while the job goes; another tab of the same person opens the page;
              Stop is pressed on the bar
        Then: the bar is built for the job's key, saying the label until the job speaks, with Stop (the job yields);
              the run is the tab's (running, "Part 1 of 4") and is still there after the reload; the other tab has no
              run; Stop ends it without the job's end (prepared stays False) and nothing is left running
        """
        text = _text(bar_page().build(Build(page="t1io_bar", route=BAR)))
        self.assertIn('"data-lex-job-progress":"KoBar.prepare"', text)
        self.assertIn("Preparing the day", text)
        self.assertIn('ui_cancel", ({ ["key"] : "KoBar.prepare"', text)

        async def steps(h):
            begun = await h.send(KoBar, "begin")
            await begun                                     # the action only: the job it hands on goes on
            going = await _until(h, KoBar, lambda f: f["ui_progress_message"].get("KoBar.prepare") == "Part 1 of 4")
            handed = list(h.results)
            await h.open_tab(BAR)                           # a reload of the tab
            reloaded = await h.fields(KoBar)
            other = h.tab()
            await other.open_tab(BAR)
            elsewhere = await other.fields(KoBar)
            await (await h.send(State, "ui_cancel", key=runs.key_of(KoBar.prepare))).wait_all()
            await begun.wait_all()
            ended = await _until(h, KoBar, lambda f: not f["ui_running"])
            return handed, going, reloaded, elsewhere, ended

        handed, going, reloaded, elsewhere, ended = _session(steps, BAR)
        self.assertEqual(handed, [KoBar.prepare], "the action hands on to the job, which has no button")
        self.assertIn("KoBar.prepare", going["ui_running"])
        self.assertIn("KoBar.prepare", reloaded["ui_running"], "a reload draws the bar of the run that goes")
        self.assertEqual(reloaded["ui_progress_message"].get("KoBar.prepare"), "Part 1 of 4")
        self.assertNotIn("KoBar.prepare", elsewhere["ui_running"], "the run is the tab's, never another tab's")
        self.assertEqual(ended["ui_running"], {})
        self.assertFalse(ended["prepared"], "Stop ended the run at its next yield")

    def test_02_1875_a_jobs_bar_is_one_per_job_and_only_for_a_job(self):
        """
        Scenario 1.1875: ui.job_progress takes a job; a job that cannot stop has no Stop; refused per item
        Given: a job that yields (prepare) and one that does not (quiet)
        When: the bars are built; ui.job_progress is given an action, a queue, an empty label; it is put in ui.each
        Then: quiet's bar has no Stop and says "Working"; each wrong declaration is refused, the loop at build
        """
        quiet = _text(ui.record(title="Q", sections=[ui.section("Q", ui.job_progress(KoBar.quiet))]).build(
            Build(page="t1io_quiet", route="/t1io/quiet")))
        self.assertIn('"data-lex-job-progress":"KoBar.quiet"', quiet)
        self.assertNotIn("ui_cancel", quiet, "a job that cannot stop is offered no Stop")
        self.assertIn("Working", quiet)
        for wrong in (lambda: ui.job_progress(KoBar.tick), lambda: ui.job_progress(KoBar.each_item),
                      lambda: ui.job_progress(KoBar.prepare, label=" ")):
            with self.assertRaises(TypeError):
                wrong()
        with self.assertRaisesRegex(PageError, "one per job"):
            ui.record(title="L", sections=[ui.section("L", ui.each(KoItems.documents, lambda doc: ui.job_progress(
                KoBar.prepare)))]).build(Build(page="t1io_loop", route="/t1io/loop"))

    # -- G46 ------------------------------------------------------------------------------------------------------

    def test_03_1876_an_items_parts_are_one_group_checked_against_the_items(self):
        """
        Scenario 1.1876: ui.each's function returns a list: one group per item, its pick and buttons checked
        Given: documents each with a tick, its lines, an owner choice, Open, Archive (a job, asks first), Note (ask=)
        When: Open, Archive and Note are sent with "b", then with "gone"; the documents lose "a" and Open is sent with
              "a"; the tick is sent for "gone"
        Then: the page draws one group per item keyed by its id, the item's lines each in its tone; "b" runs each
              handler; "gone" and the dropped "a" run nothing and say "This item is no longer here."
        """
        text = _text(items_page().build(Build(page="t1io_items", route=ITEMS)))
        self.assertEqual(text.count('"data-lex-item":"true"'), 1, "one group, drawn for every item")
        self.assertIn('["id"]', text)
        self.assertIn('["lines"]', text, "the item's own lines")

        async def steps(h):
            for key in ("b", "gone"):
                await (await h.send(KoItems, "open_document", key=key)).wait_all()
                await (await h.send(KoItems, "note", key=key, values={"text": "Seen"})).wait_all()
                await (await h.send(KoItems, "archive", key=key)).wait_all()
            await asyncio.sleep(0.2)
            await h.set_fields(KoItems, documents=[{"id": "b", "name": "Invoice", "keep": False, "owner": "",
                                                    "lines": []}])
            await (await h.send(KoItems, "open_document", key="a")).wait_all()
            await (await h.send(KoItems, "keep", key="gone", value=True)).wait_all()
            return _toasts(h)

        toasts = _session(steps, ITEMS)
        self.assertEqual(sorted(SEEN), [("archive", "b"), ("note", "b", "Seen"), ("open", "b")])
        self.assertEqual(toasts.count(GONE), 5, toasts)

    def test_04_1877_an_items_group_is_declared_as_a_list_of_parts(self):
        """
        Scenario 1.1877: what an item's function may return
        Given: ui.each over the documents
        When: the function returns an empty list, a list inside the list, a section, a plain string; one handler is
              given the keys of two lists
        Then: each is refused when the page is built, saying what to return
        """
        wrong = {
            "empty": lambda doc: [],
            "nested": lambda doc: [[ui.text("x")]],
            "section": lambda doc: [ui.text("x"), ui.section("S", ui.text("y"))],
            "text": lambda doc: [ui.text("x"), "y"],
        }
        for why, render in wrong.items():
            with self.subTest(why=why), self.assertRaises(PageError):
                ui.record(title="W", sections=[ui.section("S", ui.each(KoItems.documents, render, key="id"))]).build(
                    Build(page="t1io_w", route=f"/t1io/w-{why}"))
        with self.assertRaisesRegex(PageError, "another list"):
            ui.record(title="W", sections=[
                ui.section("A", ui.each(KoItems.documents, lambda d: ui.button("Go", KoItems.both_lists, d["id"]),
                                        key="id")),
                ui.section("B", ui.each(KoItems.others, lambda d: ui.button("Go", KoItems.both_lists, d["id"]),
                                        key="id"))]).build(Build(page="t1io_two", route="/t1io/two"))

    # -- G47 ------------------------------------------------------------------------------------------------------

    def test_05_1878_a_rows_parts_sit_beside_its_input_checked_against_the_rows(self):
        """
        Scenario 1.1878: ui.field_rows(beside=) draws each row's status, buttons and findings beside its input
        Given: the closing's rows, each with a state, a Remind button and its findings with an Accept each
        When: the form is built; Remind and Accept are sent for "valuation", then for "gone"
        Then: the parts are drawn once for all rows (one foreach, a grid line per row) and the slots stay 20; the
              slot is keyed by what draws its input only; the row's buttons run for a row the state holds, and for
              "gone" say "This item is no longer here." and run nothing
        """
        text = _text(rows_form().build(Build(page="t1io_rows", route=ROWS)))
        self.assertEqual(text.count('"data-lex-row-beside":"true"'), 1, "the parts are built once, for every row")
        self.assertIn('"data-lex-rows-grid":"steps"', text)
        self.assertIn('"steps.19"', text)
        self.assertIn("key:JSON.stringify([", text)
        self.assertNotIn("key:JSON.stringify(((", text, "a row's other cells never key its input")
        self.assertIn(".hidden", text)

        async def steps(h):
            for key in ("valuation", "gone"):
                await (await h.send(KoRows, "remind", key=key)).wait_all()
                await (await h.send(KoRows, "accept", key=key, finding="f1")).wait_all()
            return _toasts(h)

        toasts = _session(steps, ROWS)
        self.assertEqual(SEEN, [("remind", "valuation"), ("accept", "valuation", "f1")])
        self.assertEqual(toasts.count(GONE), 2, toasts)

    def test_06_1879_a_hidden_row_is_still_saved_and_checked_its_problem_named(self):
        """
        Scenario 1.1879: a row the server hides keeps its input: saved with the others and checked by its kind
        Given: "copies" hidden by the server (a number); the filter's action hides every row not open
        When: the form is sent with copies 3; then with copies "x"; then "copies" is shown and "x" sent again; the
              filter runs; the rows' hidden is set to "yes"
        Then: 3 is saved with the valuation date; "x" is marked at its slot and named above the rows ("Rows the
              filter hides need attention: Copies.") and nothing is saved; shown, only its slot is marked; the
              filter hides "copies" only; a hidden that is not True/False runs nothing (lex-app's sentence)
        """
        rows_form().build(Build(page="t1io_rows", route=ROWS))
        good = {"steps.0": "2026-06-30", "steps.0.__key": "valuation", "steps.1": "3", "steps.1.__key": "copies"}

        async def steps(h):
            await (await h.send(KoRows, "save", values=good)).wait_all()
            await (await h.send(KoRows, "save", values={**good, "steps.1": "x"})).wait_all()
            hidden = dict((await h.fields(State))["ui_invalid"])
            rows = (await h.fields(KoRows))["steps"]
            await h.set_fields(KoRows, steps=[{**row, "hidden": False} for row in rows])
            await (await h.send(KoRows, "save", values={**good, "steps.1": "x"})).wait_all()
            visible = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(KoRows, "only_open")).wait_all()
            filtered = [row.get("hidden") for row in (await h.fields(KoRows))["steps"]]
            await h.set_fields(KoRows, steps=[{**row, "hidden": "yes"} for row in rows])
            await (await h.send(KoRows, "save", values=good)).wait_all()
            return hidden, visible, filtered, _toasts(h)

        hidden, visible, filtered, toasts = _session(steps, ROWS)
        self.assertEqual(SAVED, [{"valuation": datetime.date(2026, 6, 30), "copies": 3}])
        self.assertIn("KoRows.save|steps.1", hidden)
        self.assertEqual(hidden.get("KoRows.save|steps"), "Rows the filter hides need attention: Copies.")
        self.assertIn("KoRows.save|steps.1", visible)
        self.assertNotIn("KoRows.save|steps", visible, "a row the person sees is marked where it is")
        self.assertEqual(filtered, [False, True])
        self.assertEqual(len(toasts), 1, "a malformed hidden is the project's mistake, said once")

    # -- G48 ------------------------------------------------------------------------------------------------------

    def test_07_1880_a_button_that_is_the_items_value_opens_its_dialog_for_that_item(self):
        """
        Scenario 1.1880: ui.button(item["region"], item["id"], opens=CHOOSE) in ui.each and in a table's cell
        Given: lines whose region is the button that changes it (one empty); the same as a table column's show=
        When: the pages are built; the dialog is opened for "b" and North chosen; a show= returns a text; a button
              with the item's label asks confirm=
        Then: the button shows the value, the dialog's title while it is empty, and is named "title: value"; one
              dialog serves every item; the check ran for "b" only and the choice was saved for "b"; the table's cell
              button is small and opens the same kind of dialog; the confirm= one is refused, pointing to opens=
        """
        text = _text(ui.record(title="Lines", sections=[ui.section("Lines", ui.each(
            KoChoose.lines, lambda line: ui.button(line["region"], line["id"], opens=CHOOSE), key="id"))]).build(
            Build(page="t1io_choose", route=CHOICES)))
        self.assertIn('"data-lex-value-button":"true"', text)
        self.assertGreaterEqual(text.count('rfdsI18n.t("Choose a region", "Choose a region"'), 3,
                                "the dialog's title, and the button's words and name while the value is empty")
        self.assertIn('"{title}: {value}"', text, "named by what it opens and the value")
        self.assertEqual(text.count('"data-slot":"rfds-dialog"'), 1, "one dialog for every item")
        ident = _ident(text)
        cell_button = ui.column("region", show=lambda row: ui.button(row["region"], row["id"], opens=CHOOSE_CELL))
        cell = _text(ui.record(title="T", sections=[ui.section("T", ui.table(KoChoose.table_lines, columns=[
            "id", cell_button]))]).build(Build(page="t1io_cell", route="/t1io/cell")))
        self.assertIn('"data-lex-value-button":"true"', cell, "a table's cell is the button that changes it")
        _ident(cell)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b"])).wait_all()
            opened = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"region": "North"})).wait_all()
            return opened, (await h.fields(KoChoose))["lines"]

        opened, lines = _session(steps, CHOICES)
        self.assertEqual(opened, ident)
        self.assertEqual(set(CHECKED), {"b"}, "the check ran for the item pressed only")
        self.assertEqual(lines, [{"id": "a", "region": "North"}, {"id": "b", "region": "North"}])
        with self.assertRaisesRegex(PageError, "opens=CHOOSE"):
            ui.record(title="W", sections=[ui.section("W", ui.each(KoChoose.lines, lambda line: ui.button(
                line["region"], KoChoose.drop, line["id"], confirm="Drop it?"), key="id"))]).build(
                Build(page="t1io_wc", route="/t1io/wc"))

    # -- G49 ------------------------------------------------------------------------------------------------------

    def test_08_1881_a_search_that_found_nothing_says_so_in_the_parts_place(self):
        """
        Scenario 1.1881: FIND.found_in(rows, otherwise=) puts a quiet line where nothing was found
        Given: a page with the box and, after the People table, a part following it (otherwise= the sentence)
        When: the page is built; "Zed" is searched
        Then: the line is drawn while the box holds text, reading the table's own state (read, not reading, no error,
              its search, no rows) and the box's text; after the search the table holds what the line reads:
              searched "Zed", read, nothing found
        """
        box = ui.find("Search people")
        page = ui.record(title="People", sections=[
            ui.section("Search", box),
            ui.section("People", ui.table(KoFind.people, columns=["name"], search=box),
                       ui.text("These match.", visible=box.found_in(KoFind.people, otherwise=NOBODY)))])
        ctx = Build(page="t1io_find", route=FINDING)
        text = _text(page.build(ctx))
        feed = box.feed(ctx)
        self.assertIn('"data-lex-nothing-found":"Search people"', text)
        self.assertIn('"No one matches “{text}”."', text)
        self.assertIn(f'ui_found_rx_state_?.["{feed}"]', text)
        line = text[text.index("data-lex-nothing-found") - 900:text.index("data-lex-nothing-found")]
        for read in ("loading_rx_state_", "error_rx_state_", "loaded_at_rx_state_", "query_rx_state_",
                     "total_rows_rx_state_"):
            with self.subTest(read=read):
                self.assertIn(read, line, "the line reads the table's own state")
        from lex.lex_app.reflex.ui.pages import finds

        (table_state,) = finds.tables_of(feed)

        async def steps(h):
            await (await h.send(State, "ui_find", feed=feed, text="Zed")).wait_all()
            return await _until(h, table_state, lambda f: f.get("loaded_at") and not f.get("loading"))

        held = _session(steps, FINDING)
        self.assertEqual((held["query"], held["total_rows"], held["loading"], held["error"]), ("Zed", 0, False, ""))
        self.assertNotEqual(held["loaded_at"], "")

    def test_09_1882_nothing_found_on_a_record_section_and_what_otherwise_takes(self):
        """
        Scenario 1.1882: a record page's section is replaced by the line; otherwise= is checked where it is written
        Given: a record page whose section follows the box with otherwise=
        When: it is built; otherwise= is given a blank and a number
        Then: the line stands in the section's place, drawn while the box holds text (the section itself only once
              the table has a match); each wrong otherwise= is refused
        """
        box = ui.find("Search all")
        text = _text(ui.record(title="All", sections=[
            ui.section("Search", box),
            ui.section("People", ui.table(KoFind.people, columns=["name"], search=box),
                       visible=box.found_in(KoFind.people, otherwise="Nobody called “{text}”."))]).build(
            Build(page="t1io_rec", route="/t1io/rec")))
        self.assertIn('"data-lex-nothing-found":"Search all"', text)
        self.assertIn("Nobody called", text)
        for wrong, error in ((" ", TypeError), (3, TypeError)):        # other braces: 1.1887 (review K, m-1)
            with self.subTest(wrong=wrong), self.assertRaises(error):
                box.found_in(KoFind.people, otherwise=wrong)

    def test_10_1883_a_cell_holds_a_tag_beside_its_text(self):
        """
        Scenario 1.1883: ui.column(tag=) draws a row's field as a small tag beside the cell's text
        Given: a table whose first column (the row's link) and a city column carry tags
        When: the table is built; its rows are read as the browser gets them and searched for the tag's words
        Then: the tag is drawn beside the name (the identity cell) and beside the city; the tag's field reaches the
              browser with the row and is not searched; a tag on a model table, a number column, a show= column,
              the column's own field and a name that is no field are refused
        """
        table = ui.table(KoFind.tagged, columns=[ui.column("name", tag="records"), ui.column("city", tag="kind")],
                         search=True)
        text = _text(ui.record(title="T", sections=[ui.section("T", table)]).build(
            Build(page="t1io_tag", route="/t1io/tag")))
        self.assertGreaterEqual(text.count('"data-lex-tag":"true"'), 3, "the name's (table and card) and the city's")
        self.assertIn('["records"]', text)
        self.assertIn('["kind"]', text)
        (row,) = testing.rows(KoFind.tagged, table=table)
        self.assertEqual(row["records"], "3 records")
        self.assertEqual(testing.rows(KoFind.tagged, table=table, search="records"), [], "the tag is not searched")
        from django.contrib.auth.models import Group

        with self.assertRaisesRegex(PageError, "@ui.rows"):
            ui.record(title="M", sections=[ui.section("M", ui.table(Group, columns=[ui.column("name",
                                                                                           tag="records")]))]).build(
                Build(page="t1io_model", route="/t1io/model"))
        for wrong in (lambda: ui.column("amount", kind="number", tag="records"),
                      lambda: ui.column("name", show=lambda row: ui.text(row["name"]), tag="records"),
                      lambda: ui.column("name", tag="name"), lambda: ui.column("name", tag="the records")):
            with self.assertRaises(ValueError):
                wrong()

    # -- review K (fix round 1) -----------------------------------------------------------------------------------

    def test_11_1884_a_value_buttons_dialog_opens_and_submits_only_for_an_item_the_list_holds(self):
        """
        Scenario 1.1884 (review K-1): a keyed item's button opening a dialog with no check= of the project's
        Given: lines whose region is the button opening PLAIN_DIALOG (no check=), keyed by id
        When: the dialog is opened for "zzz"; for "b" and sent; for "a", then "a" leaves the list and it is sent; the
              submit is sent straight for "zzz"
        Then: "zzz" opens nothing ("This item is no longer here."); "b" opens and its submit runs for "b"; the "a"
              sent after it left runs nothing; the straight "zzz" runs nothing
        """
        text = _text(ui.record(title="Lines", sections=[ui.section("Lines", ui.each(
            KoPlain.lines, lambda line: ui.button(line["region"], line["id"], opens=PLAIN_DIALOG), key="id"))]).build(
            Build(page="t1io_plain", route="/t1io/plain")))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["zzz"])).wait_all()
            unknown = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog", dialog=ident, args=["b"])).wait_all()
            opened = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"region": "South"})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["a"])).wait_all()
            await h.set_fields(KoPlain, lines=[{"id": "b", "region": "South"}])
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"region": "North"})).wait_all()
            await (await h.send(KoPlain, "set_region", key="zzz", values={"region": "North"})).wait_all()
            return unknown, opened, _toasts(h)

        unknown, opened, toasts = _session(steps, "/t1io/plain")
        self.assertEqual(unknown, "", "a key the list does not hold opens nothing")
        self.assertEqual(opened, ident)
        self.assertEqual(SEEN, [("set_region", "b", "South")])
        self.assertEqual(toasts.count(GONE), 3, toasts)

    def test_12_1885_a_keyed_lists_handler_used_anywhere_else_stops_the_build(self):
        """
        Scenario 1.1885 (review K-2): the keyed rule is decided when the pages are built, in either order
        Given: remove on a keyed list's buttons; archive on a plain button first; a dialog's submit on a keyed button
        When: another page places remove on a plain button; a keyed list then places archive; the dialog is opened from
              a plain button of another page; the keyed page is built again (the same places)
        Then: each second placement stops its page, naming the keyed list and both places; building the same page
              again is no clash
        """
        keyed_lines(KoPlain.remove, "/t1io/keyed-a")
        with self.assertRaisesRegex(PageError, r"keyed list `KoPlain\.lines` on /t1io/keyed-a.*also used on "
                                               r"/t1io/plain-b"):
            ui.record(title="B", sections=[ui.section("B", ui.button("Remove the old one", KoPlain.remove,
                                                                      "old"))]).build(
                Build(page="t1io_pb", route="/t1io/plain-b"))
        ui.record(title="C", sections=[ui.section("C", ui.button("Archive", KoPlain.archive, "old"))]).build(
            Build(page="t1io_pc", route="/t1io/plain-c"))
        with self.assertRaisesRegex(PageError, r"keyed list `KoPlain\.lines` on /t1io/keyed-d.*also used on "
                                               r"/t1io/plain-c"):
            keyed_lines(KoPlain.archive, "/t1io/keyed-d")
        ui.record(title="E", sections=[ui.section("E", ui.each(KoPlain.lines, lambda line: ui.button(
            line["region"], line["id"], opens=RELABEL), key="id"))]).build(Build(page="t1io_ke", route="/t1io/keyed-e"))
        with self.assertRaisesRegex(PageError, "KoPlain.relabel"):
            ui.record(title="F", sections=[ui.section("F", ui.button("Relabel", "a", opens=RELABEL))]).build(
                Build(page="t1io_pf", route="/t1io/plain-f"))
        keyed_lines(KoPlain.remove, "/t1io/keyed-a")

    def test_13_1886_a_page_built_again_forgets_its_keyed_lists(self):
        """
        Scenario 1.1886 (review n-1): a rebuilt page's keyed lists are forgotten with it
        Given: forgotten on a keyed list's button of /t1io/again
        When: "zzz" is sent; the page is built again with the list unkeyed (its last build forgotten first) and "zzz"
              is sent again; a plain button of another page then places it
        Then: the first is refused; after the rebuild "zzz" runs and the plain button builds
        """
        from lex.lex_app.reflex.ui.pages import declare

        keyed_lines(KoPlain.forgotten, "/t1io/again")

        async def steps(h):
            await (await h.send(KoPlain, "forgotten", key="zzz")).wait_all()
            declare.forget_built("/t1io/again")
            keyed_lines(KoPlain.forgotten, "/t1io/again", key=None)
            await (await h.send(KoPlain, "forgotten", key="zzz")).wait_all()
            return _toasts(h)

        toasts = _session(steps, "/t1io/again")
        self.assertEqual(toasts, [GONE])
        self.assertEqual(SEEN, [("forgotten", "zzz")])
        ui.record(title="G", sections=[ui.section("G", ui.button("Go", KoPlain.forgotten, "x"))]).build(
            Build(page="t1io_pg", route="/t1io/plain-g"))

    def test_14_1887_otherwise_fills_text_only_and_shows_every_other_brace(self):
        """
        Scenario 1.1887 (review m-1): otherwise= fills {text} only; other braces and apostrophes stay as written
        Given: a box and a table
        When: otherwise= reads "No {0} or { text } for “{text}”, it's {who}."
        Then: the page builds; the sentence as RFDS formats it with text "Ada" reads exactly that, with only {text}
              filled
        """
        from rfds.i18n import icu

        box = ui.find("Search braces")
        following = box.found_in(KoFind.people, otherwise="No {0} or { text } for “{text}”, it's {who}.")
        _text(ui.record(title="B", sections=[
            ui.section("Search", box),
            ui.section("People", ui.table(KoFind.people, columns=["name"], search=box), visible=following)]).build(
            Build(page="t1io_braces", route="/t1io/braces")))
        self.assertEqual(icu.format_message(following.otherwise, "en", {"text": "Ada"}),
                         "No {0} or { text } for “Ada”, it's {who}.")

    def test_15_1888_a_table_cells_button_acts_only_on_a_row_the_table_holds(self):
        """
        Scenario 1.1888 (re-review R1-1): a @ui.rows table's cell button opening a dialog with no check=
        Given: the table's region cell is the button opening CELL_DIALOG (no check=), its first value row["id"]
        When: the dialog is opened for "zzz" (a row the table never showed); for "a" and sent; the submit is sent
              straight for "zzz"; the cell's button is put on a model table
        Then: "zzz" opens nothing; "a" opens and its submit runs for "a"; the straight "zzz" runs nothing; each refused
              press is told; the model table is refused when it is built
        """
        cell = ui.column("region", show=lambda row: ui.button(row["region"], row["id"], opens=CELL_DIALOG))
        text = _text(ui.record(title="Cells", sections=[ui.section("Cells", ui.table(KoCells.table_lines, columns=[
            "id", cell]))]).build(Build(page="t1io_cells", route="/t1io/cells")))
        ident = _ident(text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["zzz"])).wait_all()
            unknown = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog", dialog=ident, args=["a"])).wait_all()
            opened = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"region": "South"})).wait_all()
            await (await h.send(KoCells, "pick_region", key="zzz", values={"region": "North"})).wait_all()
            return unknown, opened, _toasts(h)

        unknown, opened, toasts = _session(steps, "/t1io/cells")
        self.assertEqual(unknown, "", "a row the table does not hold opens nothing")
        self.assertEqual(opened, ident)
        self.assertEqual(SEEN, [("pick_region", "a", "South")])
        self.assertEqual(len(toasts), 2, toasts)
        from django.contrib.auth.models import Group

        with self.assertRaisesRegex(PageError, "@ui.rows"):
            ui.record(title="M", sections=[ui.section("M", ui.table(Group, columns=["name", ui.column(
                "id", show=lambda row: ui.button(row["name"], row["id"], opens=CELL_DIALOG))]))]).build(
                Build(page="t1io_cellm", route="/t1io/cell-model"))

    def test_16_1889_a_cell_button_of_a_table_keyed_by_another_field_is_checked_by_that_key(self):
        """
        Scenario 1.1889 (re-review R2-1): the cell check reads the table's own key
        Given: a table with key="code"; one cell's button passes row["code"], another row["id"] (the same key in the
               browser), each opening a dialog with no check=
        When: each dialog is opened for "zzz", then for "N-1" and sent; each submit is sent straight for "zzz"
        Then: "zzz" opens nothing and runs nothing; "N-1" opens and its submit runs for "N-1", for both buttons
        """
        by_code = ui.column("region", show=lambda row: ui.button(row["region"], row["code"], opens=BY_CODE))
        by_id = ui.column("again", label="Region again", show=lambda row: ui.button(row["region"], row["id"],
                                                                                  opens=BY_ID))
        text = _text(ui.record(title="Codes", sections=[ui.section("Codes", ui.table(
            KoCodes.code_lines, key="code", columns=["code", by_code, by_id]))]).build(
            Build(page="t1io_codes", route="/t1io/codes")))
        idents = list(dict.fromkeys(re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)))
        self.assertEqual(len(idents), 2, idents)

        async def steps(h):
            asking = []
            for ident in idents:
                await (await h.send(State, "ui_dialog", dialog=ident, args=["zzz"])).wait_all()
                asking.append((await h.fields(State))["ui_asking"])
                await (await h.send(State, "ui_dialog", dialog=ident, args=["N-1"])).wait_all()
                asking.append((await h.fields(State))["ui_asking"])
                await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"region": "South"})).wait_all()
            for handler in ("pick_by_code", "pick_by_id"):
                await (await h.send(KoCodes, handler, code="zzz", values={"region": "North"})).wait_all()
            return asking, _toasts(h)

        asking, toasts = _session(steps, "/t1io/codes")
        self.assertEqual(asking, ["", idents[0], "", idents[1]], "only a row the table holds opens")
        self.assertEqual(sorted(SEEN), [("pick_by_code", "N-1", "South"), ("pick_by_id", "N-1", "South")])
        self.assertEqual(len(toasts), 4, toasts)
