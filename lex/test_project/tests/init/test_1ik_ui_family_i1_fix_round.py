"""lex.ui family I1, fix round 1: follow-up dialogs only from their handler, values kept on the server, lex.ui's own
box group, live forms after a navigation, lengths counted as the browser counts, and the review's minors.

Intent: a dialog a handler opens as its follow-up (``ui.open_dialog``) acts on values only the server holds -- a
browser can neither open it nor send its submit, in a process that compiled the page or one that only learned it as
it started -- and those values never reach the browser. A dialog's field may be called anything. A live form reached
by a navigation runs its handlers from the first change. A text the browser let through is never refused for its
length. Rows, counters and titles drawn from the state show what the state holds; a live handler in a dialog knows
the record; a review's boxes are what holds when Confirm is pressed; one big file field does not widen every form's
bound; and what one test's server decided about its own start does not outlive it. A regression opens a follow-up
from a browser's event, runs its submit sent straight, sends its values to the browser, drops a field named "ack",
loses the first change after a navigation, refuses a text with line breaks the browser counted as fitting, lets a
live handler receive more rows than max=, shares one debounce timer between live forms, starts a review's job after
a finding appeared, or lets one harness's failed start refuse every handler of the next.
Cluster 1ik -- scenarios 1.1828-1.1843. Type: I (U for the build checks).
Covers: lex/lex_app/reflex/ui/state.py (ui_dialog, _ui_opening, ui_dialog_next, ui_dialog_submit, _ui_close_asking,
ui_open), lex/lex_app/reflex/ui/pages/dialogs.py (follow_up, follow_only, keyed, on_page, name_of, _title),
lex/lex_app/reflex/ui/review.py (plain_dialog, guard_follow_up), lex/lex_app/reflex/ui/handlers.py (_shown),
lex/lex_app/reflex/ui/forms.py (clean, _emptied, live, live_on, forget_live, forget_built, live_event),
lex/lex_app/reflex/ui/pages/forms.py (Live.watchers, live_of, Repeat._row_value, Field._counted, Field.expect),
lex/lex_app/reflex/ui/uploads.py (forms_space), lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView.confirm,
recheck), lex/lex_app/reflex/ui/testing.py (Harness start verdicts).
Run: python -m lex pytest lex/test_project/tests/init/test_1ik_ui_family_i1_fix_round.py -v
"""

from __future__ import annotations

import asyncio
import json
import os
import pathlib
import re
import tempfile
from types import SimpleNamespace
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import dashboards, shell
from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import handlers, leave, private, results, review, table_actions, testing, uploads, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, frame, jobparts, links, steps
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

DONE: list = []
CHECKED: list = []
SEEN: list = []
SENT: list = []
FINDINGS: dict = {}
STALE_REVIEW = "This review is no longer current. Open it again."


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _ident_of(declared) -> str:
    """The id the page built ``declared`` under (the last one, as a build registered it)."""
    found = [ident for ident, one in dialogs._OPENED.items() if one is declared]
    assert found, "the page built the dialog"
    return found[-1]


# -- follow-up dialogs (I1-1, I1-2) -------------------------------------------------------------------------------

class IkFollow(ui.State):
    title: str = ""

    @ui.action
    def add(self):
        return ui.open_dialog(TELL, 7)

    @ui.action
    def add_plain(self):
        return ui.open_dialog(NOTE, "secret-key-42")

    @ui.action
    def may(self, key):
        CHECKED.append(key)
        self.title = f"Tell the customer of order {key}?"

    @ui.action
    def tell(self, key, values):
        DONE.append(("tell", key, dict(values)))

    @ui.action
    def note(self, key, values):
        DONE.append(("note", key, dict(values)))


TELL = ui.dialog(IkFollow.title, fields=[ui.field("note")], submit=IkFollow.tell, check=IkFollow.may)
NOTE = ui.dialog("Add a note", fields=[ui.field("note")], submit=IkFollow.note)       # no check=
ORDERS = "/t1ik/orders"


def _orders_page() -> str:
    return _text(ui.record(title="Orders", sections=[ui.section("Orders", ui.button("Add", IkFollow.add),
                                                                ui.button("Note", IkFollow.add_plain))],
                           overlays=[TELL, NOTE]).build(Build(page="t1ik_orders", route=ORDERS)))


def _session(steps_of, route=ORDERS, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab1") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps_of(h)

    return asyncio.run(scenario())


# -- the follow-up in a backend that never compiles (I1-1) ---------------------------------------------------------

class IkDesk(ui.State):
    @ui.action
    def add(self):
        return ui.open_dialog(DESK_NOTE, 7)

    @ui.action
    def note(self, key, values):
        DONE.append(("desk", key, dict(values)))


DESK_NOTE = ui.dialog("Note on the order", fields=[ui.field("note")], submit=IkDesk.note)    # no check=


def desk():
    """The project's main(): a button whose handler opens a follow-up dialog listed in overlays=."""
    return ui.record(title="Desk", sections=[ui.section("Orders", ui.button("Add", IkDesk.add))],
                     overlays=[DESK_NOTE])


#: Every registry a page's build fills, emptied for the backend test and put back after it.
REGISTRIES = (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
              steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
              table_actions._TABLES, dialogs._OPENED, dialogs._BUILT_ON, getattr(dialogs, "_FOLLOW_ONLY", set()),
              page_forms._ACKNOWLEDGED, page_forms._ACKNOWLEDGED_ON, links._REFLEX_PAGES, shell._PLACES,
              rules._LIVE, getattr(rules, "_LIVE_ON", {}), getattr(review, "_USES", {}))


# -- dialog fields named "ack" (I1-3) ------------------------------------------------------------------------------

class IkAck(ui.State):
    findings: list[str] = []

    @ui.action
    def acked(self, values):
        DONE.append(("acked", dict(values)))

    @ui.action
    def find(self, key: int):
        self.findings = list(FINDINGS.get(key, []))

    @ui.action
    def merge(self, key: int, values):
        DONE.append(("merge", key, dict(values)))


ACK = ui.dialog("Acknowledge", fields=[ui.field("ack", required=True)], submit=IkAck.acked)
MERGE = ui.dialog("Merge", fields=[ui.field("ack", required=True)], submit=IkAck.merge, check=IkAck.find,
                  acknowledge=IkAck.findings)


# -- live forms (I1-4, M1, M2, M5, M6) -----------------------------------------------------------------------------

class IkLive(ui.State):
    cities: list[str] = []

    @ui.action
    def save(self, values):
        DONE.append(("save", dict(values)))

    @ui.action
    def region_changed(self, values):
        SEEN.append(("region", values["region"]))
        self.cities = ["Osaka"] if values["region"] == "Asia" else []

    @ui.action
    def note_save(self, values):
        DONE.append(("note", values["note"]))

    @ui.action
    def rows_save(self, values):
        DONE.append(("rows", values))

    @ui.action
    def rows_changed(self, values):
        SEEN.append(("rows", values["lines"]))

    @ui.action
    def other_save(self, values):
        DONE.append(("other", values))

    @ui.action
    def other_changed(self, values):
        SEEN.append(("other", values["x"]))

    @ui.action
    def gone_save(self, values):
        DONE.append(("gone", values))

    @ui.action
    def gone_changed(self, values):
        SEEN.append(("gone", values))

    @ui.action
    def lost_save(self, values):
        DONE.append(("lost", values))

    @ui.action
    def lost_changed(self, values):
        SEEN.append(("lost", values))


def _visit_page() -> None:
    ui.form(title="Plan a visit", submit=IkLive.save, missing=True, fields=[
        ui.field("region", options=["Europe", "Asia"], required=True, on_change=IkLive.region_changed),
        ui.field("city", options=IkLive.cities),
        ui.field("name", required=True)]).build(Build(page="t1ik_visit", route="/t1ik/visit"))
    ui.form(title="Note", submit=IkLive.note_save, fields=[ui.field("note", lines=3, max_length=5)]).build(
        Build(page="t1ik_note", route="/t1ik/note"))


class IkDialogLive(ui.State):
    classes: list[str] = []

    @ui.action
    def fund_changed(self, key, values):
        SEEN.append(("fund", key, values["fund"]))
        self.classes = [f"{values['fund']}{key}"] if values["fund"] else []

    @ui.action
    def fund_changed_unkeyed(self, values):
        return None

    @ui.action
    def pick(self, key, values):
        DONE.append(("pick", key, dict(values)))

    @ui.action
    def pick_two(self, key, values):
        return None


# -- drawn from the state (M3, M4, M9) -----------------------------------------------------------------------------

class IkDrawn(ui.State):
    lines: list[dict] = []
    note: str | None = None
    heading: str = ""

    @ui.action
    def save_lines(self, values):
        return None

    @ui.action
    def save_note(self, values):
        return None

    @ui.action
    def save_heading(self, values):
        return None


# -- a review that works out boxes (M7) ----------------------------------------------------------------------------

class IkReview(ui.State):
    def _plan_summary(self, plan: str):
        return ui.summary(ui.fact("Plan", plan), acknowledge=list(FINDINGS.get(plan, [])))

    @ui.job(confirm=ui.review("Send the plan", summary="_plan_summary"))
    def send(self, plan: str):
        SENT.append(plan)


REVIEW_JOB = f"{__name__}.IkReview.send"


# -- files (M8), and a start that failed (M11) ---------------------------------------------------------------------

class IkFiles(ui.State):
    @ui.action
    def keep_many(self, values):
        DONE.append(len(values["pages"]))

    @ui.action
    def keep_few(self, values):
        DONE.append(len(values["pages"]))


class IkPlain(ui.State):
    @ui.action
    def poke(self):
        DONE.append("poke")


def _broken_page():
    raise LookupError("the page needs a service this test does not have")


class TestCluster01ik_FamilyI1FixRound(SimpleTestCase):
    """Cluster 1ik: lex.ui family I1, fix round 1."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        for one in (DONE, CHECKED, SEEN, SENT):
            one.clear()
        FINDINGS.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    # -- I1-1 -------------------------------------------------------------------------------------------------------

    def test_01_1828_a_follow_up_dialog_opens_only_from_its_handler(self):
        """
        Scenario 1.1828: a dialog listed in overlays= opens only as its handler's follow-up, with the handler's values
        Given: the orders page, TELL (check=) and NOTE (no check) in overlays=, Add and Note opening them by
               ui.open_dialog
        When: a browser sends State.ui_dialog naming each overlay id with values it picked, and NOTE's submit with a
              forged note; NOTE's submit handler is sent straight; then Note is pressed and the dialog sent; then the
              submit is sent straight again with the same key
        Then: nothing the browser sent opens a dialog, runs a check or runs a submit; Note opens NOTE and its submit
              receives exactly the handler's key and the note, once
        """
        _orders_page()
        tell, note = _ident_of(TELL), _ident_of(NOTE)

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=tell, args=["order-999-never-shown"])).wait_all()
            await (await h.send(State, "ui_dialog", dialog=note, args=["order-999-never-shown"])).wait_all()
            forged = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=note, values={"note": "forged"})).wait_all()
            await (await h.send(IkFollow, "note", key="order-999", values={"note": "straight"})).wait_all()
            straight = list(DONE)
            await (await h.send(IkFollow, "add_plain")).wait_all()
            opened = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_dialog_submit", dialog=note, values={"note": "called"})).wait_all()
            await (await h.send(IkFollow, "note", key="secret-key-42", values={"note": "again"})).wait_all()
            return forged, straight, opened

        forged, straight, opened = _session(steps_of)
        self.assertEqual(forged, "", "a browser's event never opens a follow-up dialog")
        self.assertEqual(CHECKED, [], "nor runs its check")
        self.assertEqual(straight, [], "nor runs its submit, sent through the dialog or straight")
        self.assertEqual(opened, note, "the handler's follow-up opens it")
        self.assertEqual(DONE, [("note", "secret-key-42", {"note": "called"})], "once, with the handler's values")

    def test_02_1829_a_backend_that_only_learned_the_page_refuses_the_browser_too(self):
        """
        Scenario 1.1829: the follow-up rules hold in a production backend that never compiled the page
        Given: main() with Add (returns ui.open_dialog(DESK_NOTE, 7)) and DESK_NOTE (no check) in overlays=; the
               compile (another process) built it; this process starts with nothing and learns main() at the start
        When: a browser sends State.ui_dialog naming the compiled overlay id, and the submit sent straight with a key
              of its own; then Add is pressed and the dialog sent
        Then: the browser's events open and run nothing; Add's follow-up opens the dialog and its submit receives 7
        """
        saved = [dict(one) if isinstance(one, dict) else set(one) for one in REGISTRIES]

        def put_back():
            for registry, before in zip(REGISTRIES, saved):
                registry.clear()
                registry.update(before)

        self.addCleanup(put_back)
        for target in (mock.patch.object(shell, "_NAV", []), mock.patch.object(frame, "_FRAME", None),
                       mock.patch.object(leave, "_UNKNOWN", set()), mock.patch.object(leave, "_UNKNOWN_USES", set()),
                       mock.patch.object(leave, "_PARTS", set(), create=True),
                       mock.patch.object(dashboards, "_FIRST", {}, create=True),
                       mock.patch.object(declare, "_APP", None, create=True),
                       mock.patch.object(rx, "page", lambda **kwargs: (lambda fn: fn)),
                       mock.patch.object(dashboards, "dashboard_models", lambda *a, **k: {})):
            target.start()
            self.addCleanup(target.stop)
        before = [dict(one) if isinstance(one, dict) else set(one) for one in REGISTRIES]
        ui.dashboard(desk)()                        # the compile, in another process
        compiled = _ident_of(DESK_NOTE)
        for registry, kept in zip(REGISTRIES, before):      # this process starts with nothing of it
            registry.clear()
            registry.update(kept)
        app = SimpleNamespace(add_page=lambda page, **kwargs: None, register_lifespan_task=lambda task: None)
        structure = SimpleNamespace(main=ui.dashboard(desk), __name__="t1ik_structure")
        with mock.patch.object(dashboards, "load_structure", lambda *a, **k: structure), \
                mock.patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)

        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/")
                await (await h.send(State, "ui_dialog", dialog=compiled, args=["forged"])).wait_all()
                forged = (await h.fields(State))["ui_asking"]
                await (await h.send(IkDesk, "note", key="forged", values={"note": "straight"})).wait_all()
                straight = list(DONE)
                await (await h.send(IkDesk, "add")).wait_all()
                opened = (await h.fields(State))["ui_asking"]
                await (await h.send(State, "ui_dialog_submit", dialog=opened, values={"note": "called"})).wait_all()
                return forged, straight, opened

        forged, straight, opened = asyncio.run(scenario())
        self.assertEqual((forged, straight), ("", []), "the browser's events open and run nothing")
        self.assertEqual(opened, compiled, "the handler's follow-up opens the dialog the compile built")
        self.assertEqual(DONE, [("desk", 7, {"note": "called"})])

    # -- I1-2 -------------------------------------------------------------------------------------------------------

    def test_03_1830_a_follow_ups_values_never_reach_the_browser(self):
        """
        Scenario 1.1830: the values held for a ui.dialog stay on the server
        Given: the orders page
        When: Note is pressed (ui.open_dialog(NOTE, "secret-key-42")), then Add (TELL with 7)
        Then: no update the tab's browser was sent holds "secret-key-42"; ui_asking_args stays empty for both
        """
        _orders_page()

        async def steps_of(h):
            h.updates.clear()
            await (await h.send(IkFollow, "add_plain")).wait_all()
            first = (await h.fields(State))["ui_asking_args"]
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(IkFollow, "add")).wait_all()
            return [dict(one) for one in h.updates], first, (await h.fields(State))["ui_asking_args"]

        updates, first, second = _session(steps_of)
        self.assertNotIn("secret-key-42", json.dumps(updates, default=str))
        self.assertEqual((first, second), ([], []))

    # -- I1-3 -------------------------------------------------------------------------------------------------------

    def test_04_1831_a_dialog_field_named_ack_keeps_its_value(self):
        """
        Scenario 1.1831: lex.ui's box group has a name no field can take
        Given: ACK (a required field "ack", no acknowledge=) and MERGE (a required field "ack" and acknowledge= of one
               finding)
        When: ACK is sent with "yes, seen"; MERGE opens for order 1 and is sent with its box ticked and "noted"
        Then: both submits receive the field "ack" as entered
        """
        FINDINGS[1] = ["One file is empty."]
        ui.record(title="Acks", sections=[ui.section("Acks", ui.button("Ack", opens=ACK),
                                                     ui.button("Merge", 1, opens=MERGE))]).build(
            Build(page="t1ik_acks", route="/t1ik/acks"))
        ack, merge = _ident_of(ACK), _ident_of(MERGE)

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=ack, args=[])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ack, values={"ack": "yes, seen"})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=merge, args=[1])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=merge,
                                values={"ack": "noted", dialogs.TICKS: ["0"]})).wait_all()

        _session(steps_of, route="/t1ik/acks")
        self.assertEqual(DONE, [("acked", {"ack": "yes, seen"}), ("merge", 1, {"ack": "noted"})])
        self.assertTrue(dialogs.TICKS.startswith("_"), "a field's key never starts with _")

    # -- I1-4 -------------------------------------------------------------------------------------------------------

    def test_05_1832_the_first_change_after_a_navigation_runs_its_handler(self):
        """
        Scenario 1.1832: a live form reached by a navigation: its mount reaches the server before the page's opener
        Given: the tab on /t1ik/note; the live visit form on /t1ik/visit
        When: the browser moves to /t1ik/visit: the form's start (mount) arrives, then the opener (ui_open), then the
              region changes to Asia; and on a fresh visit with no start at all, the region changes to Europe
        Then: the missing line stays [region, name] after the opener; the first change runs region_changed and the
              line follows; without a start the first change still runs it (told against the empty form)
        """
        _visit_page()

        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab("/t1ik/note")
                await (await h.send(State, "ui_open", page="/t1ik/note")).wait_all()
                await h.navigate("/t1ik/visit")
                await h.fill(IkLive.save, {"region": "", "city": "", "name": ""}, start=True)
                await (await h.send(State, "ui_open", page="/t1ik/visit")).wait_all()
                after_open = (await h.fields(State))["ui_missing"].get("IkLive.save")
                await h.fill(IkLive.save, {"region": "Asia", "city": "", "name": ""})
                after_change = (await h.fields(State))["ui_missing"].get("IkLive.save")
                await h.navigate("/t1ik/note")
                await (await h.send(State, "ui_open", page="/t1ik/note")).wait_all()
                await h.navigate("/t1ik/visit")
                await (await h.send(State, "ui_open", page="/t1ik/visit")).wait_all()
                await h.fill(IkLive.save, {"region": "Europe", "city": "", "name": ""})
                return after_open, after_change

        after_open, after_change = asyncio.run(scenario())
        self.assertEqual(after_open, ["region", "name"], "the opener keeps the line the mount worked out")
        self.assertEqual(after_change, ["name"])
        self.assertEqual(SEEN, [("region", "Asia"), ("region", "Europe")], "each first change runs the handler")

    # -- I1-5 -------------------------------------------------------------------------------------------------------

    def test_06_1833_line_breaks_count_as_the_browser_counts_them(self):
        """
        Scenario 1.1833: max_length counts a line break as one character, as the browser's counter does
        Given: ui.field("note", lines=3, max_length=5)
        When: "ab\\r\\ncd" (what a form's payload sends for two lines) is sent, then "ab\\r\\ncde"
        Then: the first (5 characters in the browser) reaches the handler as sent; the second is refused at the field
        """
        _visit_page()

        async def steps_of(h):
            await (await h.send(IkLive, "note_save", values={"note": "ab\r\ncd"})).wait_all()
            await (await h.send(IkLive, "note_save", values={"note": "ab\r\ncde"})).wait_all()
            return (await h.fields(State))["ui_invalid"].get("IkLive.note_save|note")

        refused = _session(steps_of, route="/t1ik/note")
        self.assertEqual(DONE, [("note", "ab\r\ncd")])
        self.assertEqual(refused, "At most 5 characters.")

    # -- M1 ---------------------------------------------------------------------------------------------------------

    def test_07_1834_a_live_handler_never_receives_more_rows_than_max(self):
        """
        Scenario 1.1834: rows past max= reach a live handler as no rows
        Given: a live form whose "watch" field runs rows_changed, beside ui.repeat("lines", max=2)
        When: the form starts, then watch changes while four rows are sent; then while two are
        Then: the first run receives [] (four rows is more than any browser sends); the second the two rows
        """
        ui.form(title="Rows", submit=IkLive.rows_save, fields=[
            ui.field("watch", on_change=IkLive.rows_changed),
            ui.repeat("lines", [ui.field("item")], max=2)]).build(Build(page="t1ik_rows", route="/t1ik/rows"))
        four = {f"lines.{n}.item": "abcd"[n] for n in range(4)}

        async def steps_of(h):
            await h.fill(IkLive.rows_save, {"watch": ""}, start=True)
            await h.fill(IkLive.rows_save, {"watch": "w", **four})
            await h.fill(IkLive.rows_save, {"watch": "w2", "lines.0.item": "a", "lines.1.item": "b"})

        _session(steps_of, route="/t1ik/rows")
        self.assertEqual(SEEN, [("rows", []), ("rows", [{"item": "a"}, {"item": "b"}])])

    # -- M2 ---------------------------------------------------------------------------------------------------------

    def test_08_1835_each_live_form_waits_on_a_timer_of_its_own(self):
        """
        Scenario 1.1835: two live forms never put off each other's sending
        Given: two live forms (each with a field's on_change=)
        When: both are built
        Then: neither sends ui_form_live through Reflex's debounce (keyed by the event's name, which they share); each
              waits on a timer keyed by its own form id, 300 ms
        """
        first = _text(ui.form(title="One", submit=IkLive.other_save, fields=[
            ui.field("x", on_change=IkLive.other_changed)]).build(Build(page="t1ik_one", route="/t1ik/one")))
        second = _text(ui.form(title="Two", submit=IkLive.gone_save, fields=[
            ui.field("y", on_change=IkLive.gone_changed)]).build(Build(page="t1ik_two", route="/t1ik/two")))
        for text in (first, second):
            self.assertIn("ui_form_live", text)
            self.assertNotRegex(text.replace(" ", ""), r'"debounce"\s*:|\["debounce"\]:')
            self.assertIn("lexLiveTimers", text)
            self.assertIn("300)", text)
        keys = [set(re.findall(r'timers\[("[^"]+")\]', one)) for one in (first, second)]
        self.assertEqual([len(one) for one in keys], [1, 1], "one timer per form")
        self.assertNotEqual(keys[0], keys[1], "each form's own")

    # -- M3, M4 -----------------------------------------------------------------------------------------------------

    def test_09_1836_rows_and_counters_show_what_the_state_holds(self):
        """
        Scenario 1.1836: ui.repeat(value=State) cells are converted per kind; a counter starts from a value that is None
        Given: rows from IkDrawn.lines with a choice of numbers, a date and a date with time; a text field with
               max_length=40 starting from IkDrawn.note (None)
        When: the forms are built
        Then: a choice cell is shown as its text, a date cell as its day, a date-and-time cell as the app's wall time;
              the counter counts the value's text, None as nothing
        """
        rows = _text(ui.form(title="Lines", submit=IkDrawn.save_lines, fields=[
            ui.repeat("lines", [ui.field("size", options=[1, 2]), ui.field("day", kind="date"),
                                ui.field("at", kind="datetime")], value=IkDrawn.lines, max=3)]).build(
            Build(page="t1ik_lines", route="/t1ik/lines")))
        self.assertIn("value == null ? '' : String(value)", rows, "a choice cell as its text")
        self.assertIn(".slice(0, 10)", rows, "a date cell as its day")
        self.assertIn("lexWallTime", rows)
        self.assertRegex(rows, r'\["at"\], "[^"]+"\)', "a date-and-time cell as the app's wall time, in its zone")
        counted = _text(ui.form(title="Note", submit=IkDrawn.save_note, fields=[
            ui.field("note", max_length=40, value=IkDrawn.note)]).build(Build(page="t1ik_cnote", route="/t1ik/cn")))
        self.assertRegex(counted, r"String\(\([^)]*note[^)]*\) \?\? ''\)\.length", "None counts as nothing")

    # -- M5 ---------------------------------------------------------------------------------------------------------

    def test_10_1837_follow_ups_are_matched_by_name_and_registries_follow_the_build(self):
        """
        Scenario 1.1837: a follow-up dialog declared again is the same dialog; two that differ are not; a rebuilt page
        forgets its live forms
        Given: a page function declaring its follow-up dialog anew at each build, and two dialogs that differ only in
               their body
        When: the page is built twice and the handler opens a third copy of its dialog; the handler opening the
              second of the two differing dialogs runs; a live form's page is built again without the form
        Then: no build is refused and the copy opens on the page; the second dialog opens, not the first; filling the
              forgotten form raises (its page no longer holds it)
        """
        def note_dialog():
            return ui.dialog("Note again", fields=[ui.field("note")], submit=IkFollow.note)

        def page():
            return ui.record(title="Again", sections=[ui.section("Again", ui.button("Add", IkFollow.add_plain))],
                             overlays=[note_dialog(), FIRST, SECOND])

        global NOTE_COPY
        for _ in range(2):
            declare.forget_built("/t1ik/again")
            page().build(Build(page="t1ik_again", route="/t1ik/again"))
        NOTE_COPY = note_dialog()
        idents = {name: ident for ident, one in dialogs._OPENED.items()
                  for name, wanted in (("first", FIRST), ("second", SECOND)) if one is wanted}

        async def steps_of(h):
            await (await h.send(IkAgain, "open_copy")).wait_all()
            copy = (await h.fields(State))["ui_asking"]
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(IkAgain, "open_second")).wait_all()
            return copy, (await h.fields(State))["ui_asking"]

        copy, second = _session(steps_of, route="/t1ik/again")
        self.assertTrue(copy and copy not in idents.values(), "the copy declared anew opens as the page built it")
        self.assertEqual(second, idents["second"], "the dialog asked for, not one that only shares its title")
        ui.form(title="Lost", submit=IkLive.lost_save, fields=[
            ui.field("g", on_change=IkLive.lost_changed)]).build(Build(page="t1ik_gone", route="/t1ik/gone"))
        declare.forget_built("/t1ik/gone")
        ui.form(title="Lost", submit=IkLive.lost_save, fields=[ui.field("g")]).build(
            Build(page="t1ik_gone", route="/t1ik/gone"))

        async def fill(h):
            with self.assertRaisesRegex(ValueError, "page"):
                await h.fill(IkLive.lost_save, {"g": "x"})

        _session(fill, route="/t1ik/gone")

    # -- M6 ---------------------------------------------------------------------------------------------------------

    def test_11_1838_a_live_handler_in_a_dialog_knows_the_dialogs_record(self):
        """
        Scenario 1.1838: on_change= in a ui.dialog takes the values the dialog holds, as its submit does
        Given: PICK opened by a row button with 5; its fund field runs fund_changed(key, values)
        When: the dialog opens, its form starts and the fund changes to B; then the dialog is sent; and a dialog whose
              on_change= takes only values is built behind a button passing a value
        Then: fund_changed received 5 and B and set the classes; the submit received 5 and the values; the other is
              refused when the page is built, naming on_change=
        """
        pick = ui.dialog("Pick", fields=[ui.field("fund", options=["A", "B"], on_change=IkDialogLive.fund_changed),
                                         ui.field("cls", options=IkDialogLive.classes)], submit=IkDialogLive.pick)
        ui.record(title="Funds", sections=[ui.section("Funds", ui.button("Pick", 5, opens=pick))]).build(
            Build(page="t1ik_funds", route="/t1ik/funds"))
        ident = _ident_of(pick)

        async def steps_of(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[5])).wait_all()
            await h.fill(IkDialogLive.pick, {"fund": "", "cls": ""}, start=True)
            await h.fill(IkDialogLive.pick, {"fund": "B", "cls": ""})
            classes = (await h.fields(IkDialogLive))["classes"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"fund": "B", "cls": "B5"})).wait_all()
            return classes

        classes = _session(steps_of, route="/t1ik/funds")
        self.assertEqual(SEEN, [("fund", 5, "B")])
        self.assertEqual(classes, ["B5"])
        self.assertEqual(DONE, [("pick", 5, {"fund": "B", "cls": "B5"})])
        wrong = ui.dialog("Pick two", fields=[ui.field("f", on_change=IkDialogLive.fund_changed_unkeyed)],
                          submit=IkDialogLive.pick_two)
        with self.assertRaisesRegex(PageError, "on_change="):
            ui.record(title="Wrong", sections=[ui.section("W", ui.button("Pick", 5, opens=wrong))]).build(
                Build(page="t1ik_wrong", route="/t1ik/wrong"))

    # -- M7 ---------------------------------------------------------------------------------------------------------

    def test_12_1839_a_reviews_boxes_are_worked_out_again_at_confirm(self):
        """
        Scenario 1.1839: Confirm runs the summary again; a finding that appeared makes the review no longer current
        Given: a reviewed job whose summary returns a box per finding of the plan
        When: P-1 opens with one finding, a second appears, and Confirm is pressed with the box ticked; then P-2 opens
              with one finding that stays, and Confirm is pressed with it ticked
        Then: P-1's job does not run, the review closes and says it is no longer current; P-2's runs once
        """
        FINDINGS["P-1"] = ["P-1 has a late payment"]
        FINDINGS["P-2"] = ["P-2 has no contact"]

        async def confirm(h, plan):
            await (await h.send(jobparts.ReviewView, "open", dialog="t1ik-review", job=REVIEW_JOB,
                                args=[plan])).wait_all()
            await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
            await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
            for _ in range(40):
                await asyncio.sleep(0.05)
                if SENT or not (await h.fields(jobparts.ReviewView))["asking"]:
                    break

        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab()
                await (await h.send(jobparts.ReviewView, "open", dialog="t1ik-review", job=REVIEW_JOB,
                                    args=["P-1"])).wait_all()
                FINDINGS["P-1"] = [*FINDINGS["P-1"], "P-1 has a second finding"]
                await (await h.send(jobparts.ReviewView, "tick", index=0, value=True))
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
                for _ in range(40):
                    await asyncio.sleep(0.05)
                    if not (await h.fields(jobparts.ReviewView))["asking"]:
                        break
                first = list(SENT), (await h.fields(jobparts.ReviewView))["asking"]
                toasts = [one.message for one in h.results if isinstance(one, results.Toast)]
                await confirm(h, "P-2")
                await asyncio.sleep(0.2)
                return first, toasts

        (sent_first, asking), toasts = asyncio.run(scenario())
        self.assertEqual((sent_first, asking), ([], ""), "a finding appeared: nothing runs, the review closes")
        self.assertIn(STALE_REVIEW, toasts)
        self.assertEqual(SENT, ["P-2"])

    # -- M8 ---------------------------------------------------------------------------------------------------------

    def test_13_1840_a_big_file_field_has_an_area_of_its_own(self):
        """
        Scenario 1.1840: max_files=500 bounds that field's own area, never the area every form shares
        Given: a form with a file field of max_files=500 (10 MB each), and a form with a small file field
        When: both are built, and two files are dropped on the big field
        Then: the shared forms area stays at 200 MB; the big field's area is sized for it (5000 MB) and holds the two
              files; the small field still uses the shared area
        """
        ui.form(title="Many", submit=IkFiles.keep_many, fields=[
            ui.field("pages", kind="file", accept=[".txt"], max_files=500)]).build(
            Build(page="t1ik_many", route="/t1ik/many"))
        ui.form(title="Few", submit=IkFiles.keep_few, fields=[
            ui.field("pages", kind="file", accept=[".txt"], max_files=2)]).build(
            Build(page="t1ik_few", route="/t1ik/few"))
        big = uploads._FIELDS[f"{rules.ident(IkFiles.keep_many)}|pages"].space
        small = uploads._FIELDS[f"{rules.ident(IkFiles.keep_few)}|pages"].space
        self.assertEqual(small, uploads.FORMS)
        self.assertNotEqual(big, uploads.FORMS)
        self.assertEqual(workspace.declared()[uploads.FORMS].max_mb, 200)
        self.assertEqual(workspace.declared()[big].max_mb, 5000)

        async def steps_of(h):
            status = await h.upload(IkFiles.keep_many, "pages", {"a.txt": b"a", "b.txt": b"b"})
            area = workspace.find(big, tab=h.token, owner="anna")
            return status, list(area.files) if area is not None else None

        status, files = _session(steps_of, route="/t1ik/many")
        self.assertEqual(status, 202)
        self.assertEqual(len(files or []), 2)

    # -- M9 ---------------------------------------------------------------------------------------------------------

    def test_14_1841_a_dialog_titled_by_an_empty_state_value_still_has_a_name(self):
        """
        Scenario 1.1841: a state title nothing has filled yet falls back to the submit's words
        Given: ui.dialog(IkDrawn.heading, ..., submit_label="Save the heading") without check=
        When: its page is built
        Then: the title shows the state value while it holds text, "Save the heading" while it is empty
        """
        named = ui.dialog(IkDrawn.heading, fields=[ui.field("h")], submit=IkDrawn.save_heading,
                          submit_label="Save the heading")
        text = _text(ui.record(title="Heads", sections=[ui.section("H", ui.button("Edit", opens=named))]).build(
            Build(page="t1ik_heads", route="/t1ik/heads")))
        self.assertIn("ik_drawn.heading_rx_state_", text)
        self.assertRegex(text, r'\?\s*\S*ik_drawn\.heading_rx_state_\s*:\s*rfdsI18n\.t\("Save the heading"',
                         "the state value while it holds text, else the submit's words")

    # -- M11 --------------------------------------------------------------------------------------------------------

    def test_15_1842_one_harness_failed_start_does_not_refuse_the_next_ones_handlers(self):
        """
        Scenario 1.1842: what a harness's server decided about its own start ends with it
        Given: a raw page that cannot be built outside its project
        When: a harness's server learns the app (the page fails; every handler no build has shown is refused there),
              then a plain action is sent in that harness and in the next one
        Then: refused in the first; it runs in the next, and the process's start verdicts are as before
        """
        before = set(leave._UNKNOWN)
        with mock.patch.dict(leave._RAW, {"/t1ik/broken": _broken_page}, clear=True), \
                self.assertLogs("lex.lex_app.reflex.ui.leave", level="WARNING"):
            async def first():
                async with testing.Harness(user="anna") as h:
                    await h.open_tab()
                    leave.learn_all_raw()           # the server learns the app as it starts (or on a reconnect)
                    await (await h.send(IkPlain, "poke")).wait_all()
                    return list(DONE)

            refused = asyncio.run(first())

        async def second():
            async with testing.Harness(user="anna") as h:
                await h.open_tab()
                await (await h.send(IkPlain, "poke")).wait_all()

        asyncio.run(second())
        self.assertEqual(refused, [], "refused while that server's start had failed")
        self.assertEqual(DONE, ["poke"], "the next server starts as the process was")
        self.assertEqual(set(leave._UNKNOWN), before, "the process's start verdict is as before")

    # -- I1-1, the submit guard ---------------------------------------------------------------------------------------

    def test_16_1843_a_follow_ups_submit_is_never_shared_with_a_plain_use(self):
        """
        Scenario 1.1843: a dialog without check= listed in overlays= keeps its submit to itself
        Given: SHARED, a dialog without check= whose submit a plain button of the page also runs
        When: the page is built
        Then: the build is refused, naming the submit and ui.open_dialog
        """
        with self.assertRaisesRegex(PageError, "ui.open_dialog"):
            run = ui.button("Run", IkShared.run, 1, ask=[ui.field("x")])
            ui.record(title="Shared", sections=[ui.section("S", run)], overlays=[SHARED]).build(
                Build(page="t1ik_shared", route="/t1ik/shared"))


class IkAgain(ui.State):
    @ui.action
    def open_copy(self):
        return ui.open_dialog(NOTE_COPY, "k")

    @ui.action
    def open_second(self):
        return ui.open_dialog(SECOND, "k")

    @ui.action
    def first(self, key, values):
        return None


class IkShared(ui.State):
    @ui.action
    def run(self, key, values):
        return None


NOTE_COPY = None
FIRST = ui.dialog("Same title", ui.note("The first."), fields=[ui.field("one")], submit=IkAgain.first)
SECOND = ui.dialog("Same title", ui.note("The second."), fields=[ui.field("one")], submit=IkAgain.first)
SHARED = ui.dialog("Shared", fields=[ui.field("x")], submit=IkShared.run)
