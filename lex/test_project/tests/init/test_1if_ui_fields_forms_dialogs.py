"""lex.ui family I1: fields, forms and dialogs -- live fields, file reads on drop, more files, a counted maximum length,
rows from the state, a dialog that names its record, boxes worked out when a confirmation opens, a dialog opened as a
handler's follow-up.

Intent: a tool page asks for input that reacts as it is filled in -- a choice that loads what another field offers, a
file read the moment it arrives, a "still missing" line -- and for confirmations whose boxes depend on what was found.
Written by hand, each is a raw component with its own events and its own checks; lex.ui does it with the server
deciding everything: the browser sends the whole form, the server works out what changed, every value reaching a
handler is read by its field's own rules, the boxes are counted against the list the server copied when the dialog
opened, and a follow-up dialog's values never cross the browser. A regression lets an unchecked value reach a live
handler, runs a handler for a field that did not change, marks a form sent or a field wrong from a live handler,
counts boxes against a list the browser sent or a list that changed, opens a follow-up dialog that is not on the page
or with values a browser named, accepts a text over its maximum, or caps a drop at 20 files.
Cluster 1if -- scenarios 1.1630-1.1647. Type: I (U for the build checks).
Covers: lex/lex_app/reflex/ui/forms.py (Expect.most/live, clean, check, receive, live registry, missing),
lex/lex_app/reflex/ui/pages/forms.py (field on_change/max_length, repeat value=, form missing=, live controls),
lex/lex_app/reflex/ui/pages/dialogs.py (Var title, acknowledge=, follow_up, on_page), lex/lex_app/reflex/ui/state.py
(ui_form_live, ui_dialog_next, ui_dialog_submit ticks), lex/lex_app/reflex/ui/results.py (open_dialog),
lex/lex_app/reflex/ui/handlers.py (_shown, live receives), lex/lex_app/reflex/ui/review.py (summary acknowledge=),
lex/lex_app/reflex/ui/pages/jobparts.py (ReviewView.open), lex/lex_app/reflex/ui/testing.py (Harness.fill).
Run: python -m lex pytest lex/test_project/tests/init/test_1if_ui_fields_forms_dialogs.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import os
import pathlib
import re
import tempfile
from unittest import mock

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import private, results, review, testing, workspace
from lex.lex_app.reflex.ui.pages import dialogs, jobparts
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
CREATED: list = []
CHECKED: list = []
SENT: list = []
REGIONS = {"Europe": ["Berlin", "Oslo"], "Asia": ["Osaka", "Seoul"]}
FINDINGS: dict = {}
STALE = "This dialog is no longer current. Open it again."
CANNOT = "This cannot be done."


# -- live fields (G23, G28, G30) --------------------------------------------------------------------------------

class IfLive(ui.State):
    """A form whose region loads the cities, whose year is watched, and whose code may be refused live."""

    cities: list[str] = []
    title: str = ""
    region_start: str = ""

    @ui.action
    def region_changed(self, values):
        SEEN.append(("region", dict(values)))
        self.cities = REGIONS.get(values["region"] or "", [])
        self.title = f"Visit to {values['region']}"

    @ui.action
    def year_changed(self, values):
        SEEN.append(("year", values["year"]))

    @ui.action
    def code_changed(self, values):
        SEEN.append(("code", values["code"]))
        raise ui.Refuse("That code is unknown.")

    @ui.action
    def create(self, values):
        CREATED.append(dict(values))

    @ui.job
    def slow_changed(self, values):
        return None

    @ui.action
    def two_params(self, key, values):
        return None

    @ui.action
    def plain_create(self, values):
        CREATED.append(dict(values))

    @ui.action
    def not_live(self, values):
        CREATED.append(dict(values))

    @ui.action
    def wizard_create(self, values):
        CREATED.append(dict(values))


def live_form():
    return ui.form(title="Plan a visit", submit=IfLive.create, missing=True, fields=[
        ui.field("region", options=["Europe", "Asia"], required=True, on_change=IfLive.region_changed),
        ui.field("city", options=IfLive.cities),
        ui.field("reason", required=True, visible_when=("region", "Asia")),
        ui.field("year", kind="year", on_change=IfLive.year_changed),
        ui.field("code", on_change=IfLive.code_changed),
        ui.field("name", required=True, value=IfLive.title),
        ui.field("start", options=["a", "b"], value=IfLive.region_start),
    ])


LIVE_ROUTE = "/t1if/visit"
EMPTY = {"region": "", "city": "", "reason": "", "year": "", "code": "", "name": "", "start": ""}


def _text(component: rx.Component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _live_page() -> str:
    return _text(live_form().build(Build(page="t1if_visit", route=LIVE_ROUTE)))


def _session(steps, route=LIVE_ROUTE, user="anna"):
    async def scenario():
        async with testing.Harness(user=user, token="tab1") as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route))
            return await steps(h)

    return asyncio.run(scenario())


# -- files read as they are dropped (G28, G29) ------------------------------------------------------------------

class IfFiles(ui.State):
    """A form that reads a bundle as soon as it is dropped, and one that takes many files."""

    title: str = ""

    @ui.action
    def read_bundle(self, values):
        files = values["bundle"]
        SEEN.append(("bundle", [(one.name, one.read()) for one in files]))
        self.title = ", ".join(one.name for one in files)

    @ui.action
    def send(self, values):
        CREATED.append(dict(values))

    @ui.action
    def keep_many(self, values):
        CREATED.append(len(values["pages"]))


FILES_ROUTE = "/t1if/bundle"
MANY_ROUTE = "/t1if/many"


def _files_pages() -> None:
    ui.form(title="Read a bundle", submit=IfFiles.send, fields=[
        ui.field("bundle", kind="file", accept=[".txt"], max_files=3, on_change=IfFiles.read_bundle),
        ui.field("title", value=IfFiles.title)]).build(Build(page="t1if_bundle", route=FILES_ROUTE))
    ui.form(title="Many pages", submit=IfFiles.keep_many, fields=[
        ui.field("pages", kind="file", accept=[".txt"], max_files=40, max_mb=0.01)]).build(
        Build(page="t1if_many", route=MANY_ROUTE))


# -- a counted maximum length (G35), rows from the state (G21) --------------------------------------------------

class IfText(ui.State):
    lines: list[dict] = [{"item": "Paper", "qty": 2}, {"item": "Ink", "qty": 1}]

    @ui.action
    def save_note(self, values):
        CREATED.append(values["note"])

    @ui.action
    def save_lines(self, values):
        CREATED.append(values["lines"])

    @ui.action
    def save_notes(self, values):
        CREATED.append(values)

    @ui.action
    def save_plain(self, values):
        CREATED.append(values)

    @ui.action
    def save_plain_two(self, values):
        CREATED.append(values)


# -- dialogs: a title from the state (G22), boxes from the check (G27), follow-ups (G33) -------------------------

class IfDialogs(ui.State):
    notify_title: str = ""
    findings: list[str] = []
    told: dict = {}
    merged: list = []

    @ui.action
    def add(self):
        return ui.open_dialog(NOTIFY, 7)

    @ui.action
    def add_nine(self):
        return ui.open_dialog(NOTIFY, 9)

    @ui.action
    def add_elsewhere(self):
        return ui.open_dialog(ELSEWHERE, 3)

    @ui.action
    def may_notify(self, key: int):
        CHECKED.append(key)
        if key == 9:
            raise ui.Refuse("Order 9 has no contact.")
        self.notify_title = f"Tell the customer of order {key}?"

    @ui.action
    def notify(self, key: int, values):
        self.told = {"key": key, **values}

    @ui.action
    def find(self, key: int):
        self.findings = list(FINDINGS.get(key, []))

    @ui.action
    def merge(self, key: int, values):
        self.merged = [*self.merged, key]

    @ui.action
    def elsewhere(self, key: int, values):
        return None

    @ui.action
    def load_opens(self):
        return None


NOTIFY = ui.dialog(IfDialogs.notify_title, ui.text(IfDialogs.notify_title), fields=[ui.field("note")],
                   submit=IfDialogs.notify, submit_label="Tell", check=IfDialogs.may_notify)
ELSEWHERE = ui.dialog("Somewhere else", fields=[ui.field("note")], submit=IfDialogs.elsewhere)
MERGE = ui.dialog("Merge the files", ui.note("Each finding is confirmed once."), submit=IfDialogs.merge,
                  check=IfDialogs.find, acknowledge=IfDialogs.findings)
ORDERS_ROUTE = "/t1if/orders"


def _orders_page() -> str:
    return _text(ui.record(title="Orders", sections=[ui.section("Orders", ui.button("Add", IfDialogs.add),
                                                                ui.button("Merge", 1, opens=MERGE))],
                           overlays=[NOTIFY]).build(Build(page="t1if_orders", route=ORDERS_ROUTE)))


def _follow_id(text: str) -> str:
    """The id of the one dialog the page draws that no button opens: the follow-up of ``overlays=``."""
    opened = set(re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text))
    sent = set(re.findall(r'ui_dialog_submit", \(\{ \["dialog"\] : "([^"]+)"', text))
    found = sorted(sent - opened)
    assert len(found) == 1, f"one follow-up dialog among {sorted(sent)} (buttons open {sorted(opened)})"
    return found[0]


def _opened_id(text: str) -> str:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "a button opens its dialog through State.ui_dialog"
    return found[0]


# -- a review whose summary works out the boxes (G27) -----------------------------------------------------------

class IfReview(ui.State):
    def _plan_summary(self, plan: str):
        return ui.summary(ui.fact("Plan", plan), acknowledge=[f"{plan} has a late payment", f"{plan} has no contact"])

    @ui.job(confirm=ui.review("Send the plan", summary="_plan_summary", acknowledge=["I checked the amounts"]))
    def send(self, plan: str):
        SENT.append(plan)

    def _many_summary(self, plan: str):
        return ui.summary(ui.fact("Plan", plan), acknowledge=[f"finding {n}" for n in range(51)])

    @ui.job(confirm=ui.review("Send many", summary="_many_summary"))
    def send_many(self, plan: str):
        SENT.append(plan)


REVIEW_JOB = f"{__name__}.IfReview.send"


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


class TestCluster01if_FieldsFormsDialogs(SimpleTestCase):
    """Cluster 1if: lex.ui family I1."""

    def setUp(self):
        workspace.clear()
        private.clear()
        review.clear()
        for one in (SEEN, CREATED, CHECKED, SENT):
            one.clear()
        FINDINGS.clear()
        self.dir = tempfile.TemporaryDirectory()
        patcher = mock.patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(self.dir.name) / "ws")})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.dir.cleanup)

    # -- G35 ------------------------------------------------------------------------------------------------------

    def test_01_1630_a_text_longer_than_max_length_is_refused_on_the_server(self):
        """
        Scenario 1.1630: ui.field(max_length=) is enforced on the server, counted on the trimmed text
        Given: a form with ui.field("note", max_length=5, required=True)
        When: "  hello  " is sent, then "hello!"; and max_length= is given to a number, as 0, as True, as 100001
        Then: the first reaches the handler as "hello"; the second is refused at the field ("At most 5 characters.")
              and the handler does not run; each wrong declaration is a TypeError naming max_length=
        """
        ui.form(title="Note", submit=IfText.save_note, fields=[ui.field("note", max_length=5, required=True)]).build(
            Build(page="t1if_note", route="/t1if/note"))

        async def steps(h):
            await (await h.send(IfText, "save_note", values={"note": "  hello  "})).wait_all()
            await (await h.send(IfText, "save_note", values={"note": "hello!"})).wait_all()
            return await h.fields(State)

        after = _session(steps, route="/t1if/note")
        self.assertEqual(CREATED, ["hello"], "the trimmed text fits; the longer one never reached the handler")
        self.assertEqual(after["ui_invalid"].get("IfText.save_note|note"), "At most 5 characters.")
        for wrong in ({"kind": "number"}, {"options": ["a"]}):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(TypeError, "max_length="):
                ui.field("note", max_length=5, **wrong)
        for most in (0, True, 100_001, "5"):
            with self.subTest(most=most), self.assertRaisesRegex(TypeError, "max_length="):
                ui.field("note", max_length=most)

    def test_02_1631_the_limit_and_a_live_count_are_drawn(self):
        """
        Scenario 1.1631: the browser stops at max_length and counts the characters as they are typed
        Given: a one-line field with max_length=40 and a several-line field with max_length=280
        When: the form is built
        Then: both inputs carry maxLength; the one-line input counts on input with RFDS's rfdsCountChars into a counter
              under it; the text area uses RFDS's own counter (show_count); a field without max_length has neither
        """
        text = _text(ui.form(title="Notes", submit=IfText.save_notes, fields=[
            ui.field("note", max_length=40), ui.field("body", lines=4, max_length=280)]).build(
            Build(page="t1if_notes", route="/t1if/notes")))
        self.assertIn("maxLength:40", text.replace(" ", ""))
        self.assertIn("maxLength:280", text.replace(" ", ""))
        self.assertGreaterEqual(len(re.findall(r"rfdsCountChars\(e\.target", text)), 2, "each counts as it is typed")
        self.assertGreaterEqual(text.count("rfds-field-count"), 2, "a counter under each field")
        self.assertIn("/ 40", text)
        self.assertIn("/ 280", text)
        plain = _text(ui.form(title="Plain", submit=IfText.save_plain, fields=[ui.field("note")]).build(
            Build(page="t1if_plain", route="/t1if/plain")))
        self.assertNotIn("rfds-field-count", plain)
        self.assertNotIn("maxLength", plain)

    # -- G29 ------------------------------------------------------------------------------------------------------

    def test_03_1632_a_drop_takes_up_to_500_files_within_the_fields_limits(self):
        """
        Scenario 1.1632: max_files= takes up to 500; each drop is still checked against the field's own limit
        Given: a file field with max_files=40
        When: 30 files are dropped at once, then 11 more (41 in all); and max_files=500 and 501 are declared
        Then: the 30 are taken and listed; the 11 are refused whole ("Choose at most 40 files.") and the field still
              holds 30; 500 is accepted, 501 is a TypeError naming the bound
        """
        _files_pages()

        async def steps(h):
            first = await h.upload(IfFiles.keep_many, "pages", [(f"p{n}.txt", b"page") for n in range(30)])
            listed = len(next(iter((await h.fields(State))["ui_uploads"].values()), []))
            second = await h.upload(IfFiles.keep_many, "pages", [(f"q{n}.txt", b"page") for n in range(11)])
            after = await h.fields(State)
            return first, listed, second, after

        first, listed, second, after = _session(steps, route=MANY_ROUTE)
        self.assertEqual((first, listed), (202, 30))
        self.assertIn(second, (202, 400), "answered; what counts is the field")
        self.assertEqual(after["ui_invalid"].get("IfFiles.keep_many|pages"), "Choose at most 40 files.")
        self.assertEqual(len(next(iter(after["ui_uploads"].values()))), 30, "the refused drop left nothing")
        ui.field("pages", kind="file", accept=[".pdf"], max_files=500)
        with self.assertRaisesRegex(TypeError, "1 to 500"):
            ui.field("pages", kind="file", accept=[".pdf"], max_files=501)

    # -- G30 ------------------------------------------------------------------------------------------------------

    def test_04_1633_a_changed_field_runs_its_handler_with_checked_values(self):
        """
        Scenario 1.1633: the server works out which field changed and runs that field's on_change
        Given: the live form (region, year and code with on_change=), its mount sent as the start
        When: region becomes "Asia"; the same values are sent again; year becomes "20", then "2026"
        Then: the start runs nothing; Asia runs region_changed once with every value read by its field (city None,
              year None) and the cities follow; the same values run nothing; "20" runs year_changed with None (not a
              year yet), "2026" with the int 2026; nothing else ran
        """
        _live_page()

        async def steps(h):
            await h.fill(IfLive.create, EMPTY, start=True)
            started = list(SEEN)
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia"})
            cities = (await h.fields(IfLive))["cities"]
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia"})
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia", "year": "20"})
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia", "year": "2026"})
            return started, cities

        started, cities = _session(steps)
        self.assertEqual(started, [], "the start is only the baseline")
        self.assertEqual(cities, ["Osaka", "Seoul"], "the city's options follow")
        self.assertEqual([one[0] for one in SEEN], ["region", "year", "year"])
        region_values = SEEN[0][1]
        self.assertEqual((region_values["region"], region_values["city"], region_values["year"]), ("Asia", None, None))
        self.assertEqual([SEEN[1][1], SEEN[2][1]], [None, 2026])

    def test_05_1634_a_live_handler_marks_nothing_and_says_no_in_a_toast(self):
        """
        Scenario 1.1634: a live handler's values are checked even when its event is sent straight; it marks nothing
        Given: the live form built
        When: year_changed is sent straight with year "abc" and region "Mars"; then code changes (its handler refuses)
        Then: year_changed received year None and region None; no field message, no "sent", no result, no refusal
              above the submit button; the code's refusal is a toast
        """
        _live_page()

        async def steps(h):
            await (await h.send(IfLive, "year_changed", values={"year": "abc", "region": "Mars"})).wait_all()
            await h.fill(IfLive.create, EMPTY, start=True)
            await h.fill(IfLive.create, {**EMPTY, "code": "X1"})
            return await h.fields(State), _toasts(h)

        after, toasts = _session(steps)
        self.assertEqual(SEEN[0], ("year", None))
        self.assertEqual(SEEN[1], ("code", "X1"))
        for name in ("ui_invalid", "ui_sent", "ui_done", "ui_refused"):
            with self.subTest(name=name):
                self.assertEqual({k: v for k, v in after[name].items() if k.startswith("IfLive")}, {})
        self.assertIn("That code is unknown.", toasts)

    def test_06_1635_on_change_is_declared_rightly_or_refused(self):
        """
        Scenario 1.1635: on_change= is an @ui.action taking values, on a field of a form or a dialog
        Given: on_change= a job, a handler taking (key, values), the form's own submit, a field in a ui.repeat row,
               a field in a button's ask=, a plain function
        When: each is declared and built
        Then: each is refused (TypeError or PageError) naming on_change=; a form without on_change= or missing= is
              drawn without the live event, the live form sends State.ui_form_live 300 ms after the last change
        """
        with self.assertRaisesRegex(TypeError, "on_change="):
            ui.field("year", on_change=IfLive.slow_changed)
        with self.assertRaisesRegex(TypeError, "on_change="):
            ui.field("year", on_change=lambda values: None)
        for fields, why in (([ui.field("a", on_change=IfLive.two_params)], "values"),
                            ([ui.field("a", on_change=IfLive.plain_create)], "submit"),
                            ([ui.repeat("rows", [ui.field("a", on_change=IfLive.year_changed)])], "row")):
            with self.subTest(why=why), self.assertRaisesRegex(PageError, "on_change="):
                ui.form(title="Wrong", submit=IfLive.plain_create, fields=fields).build(
                    Build(page="t1if_wrong", route=f"/t1if/wrong-{why}"))
        with self.assertRaisesRegex(PageError, "on_change="):
            ui.embed(ui.button("Ask", IfLive.two_params, 1, ask=[ui.field("a", on_change=IfLive.year_changed)]),
                     name="t1if_ask")
        plain = _text(ui.form(title="Plain", submit=IfText.save_plain_two, fields=[ui.field("note")]).build(
            Build(page="t1if_plain2", route="/t1if/plain2")))
        self.assertNotIn("ui_form_live", plain)
        live = _live_page()
        self.assertIn("ui_form_live", live)
        self.assertIn("lexLiveTimers", live, "sent 300 ms after the last change, on the form's own timer")
        self.assertIn(", 300)", live)

    # -- G23 ------------------------------------------------------------------------------------------------------

    def test_07_1636_a_still_missing_line_worked_out_on_the_server(self):
        """
        Scenario 1.1636: ui.form(missing=True) names the required fields shown and still empty
        Given: the live form: region and name required, reason required and shown only for Asia
        When: the form starts empty; region becomes Asia; then name and reason are filled
        Then: ui_missing holds [region, name], then [reason, name], then nothing; the page draws "Still missing:" from
              ui_missing with the fields' own labels
        """
        text = _live_page()
        self.assertIn('rfdsI18n.t("Still missing:", "Still missing:"', text)
        self.assertIn("ui_missing", text)

        async def steps(h):
            seen = []
            await h.fill(IfLive.create, EMPTY, start=True)
            seen.append((await h.fields(State))["ui_missing"].get("IfLive.create"))
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia"})
            seen.append((await h.fields(State))["ui_missing"].get("IfLive.create"))
            await h.fill(IfLive.create, {**EMPTY, "region": "Asia", "name": "Anna", "reason": "Fair"})
            seen.append((await h.fields(State))["ui_missing"].get("IfLive.create"))
            return seen

        self.assertEqual(_session(steps), [["region", "name"], ["reason", "name"], []])

    def test_08_1637_in_a_live_form_a_field_follows_its_state_value(self):
        """
        Scenario 1.1637: a field whose value= is a state value shows it again when a handler changes it
        Given: the live form (name starts from IfLive.title, start from IfLive.region_start); a form that is not
               live with the same kind of fields
        When: both are built, and region changes in the live one
        Then: the live form marks both fields as following their state value (data-lex-follows), keyed by it; the
              handler set IfLive.title, which the name field shows; the form that is not live has no follower
        """
        text = _live_page()
        self.assertEqual(sorted(set(re.findall(r'"data-lex-follows":"(\w+)"', text))), ["name", "start"])
        self.assertIn("if_live.title_rx_state_", text)
        plain = _text(ui.form(title="Not live", submit=IfLive.not_live, fields=[
            ui.field("name", value=IfLive.title)]).build(Build(page="t1if_notlive", route="/t1if/notlive")))
        self.assertNotIn("data-lex-follows", plain)

        async def steps(h):
            await h.fill(IfLive.create, EMPTY, start=True)
            await h.fill(IfLive.create, {**EMPTY, "region": "Europe"})
            return (await h.fields(IfLive))["title"]

        self.assertEqual(_session(steps), "Visit to Europe")

    # -- G28 ------------------------------------------------------------------------------------------------------

    def test_09_1638_a_dropped_file_is_read_by_its_fields_handler(self):
        """
        Scenario 1.1638: a file field's on_change runs once the server took a drop, with the staged files
        Given: a form with a .txt file field (on_change=IfFiles.read_bundle) and a title field following IfFiles.title
        When: the form starts; a.txt is dropped and the form's values are sent; they are sent again unchanged; a .pdf
              is dropped (refused) and the values are sent again
        Then: read_bundle ran once, with the staged a.txt it read ("hello"), and set the title; the unchanged values
              and the refused drop ran nothing
        """
        _files_pages()

        async def steps(h):
            await h.fill(IfFiles.send, {"title": ""}, start=True)
            taken = await h.upload(IfFiles.send, "bundle", {"a.txt": b"hello"})
            await h.fill(IfFiles.send, {"title": ""})
            await h.fill(IfFiles.send, {"title": ""})
            await h.upload(IfFiles.send, "bundle", {"b.pdf": b"%PDF"})
            refused = (await h.fields(State))["ui_invalid"].get("IfFiles.send|bundle", "")
            await h.fill(IfFiles.send, {"title": ""})
            return taken, refused, (await h.fields(IfFiles))["title"]

        taken, refused, title = _session(steps, route=FILES_ROUTE)
        self.assertEqual(taken, 202)
        self.assertIn("b.pdf", refused, "the .pdf was refused at the field")
        self.assertEqual(SEEN, [("bundle", [("a.txt", b"hello")])])
        self.assertEqual(title, "a.txt")

    # -- G21 ------------------------------------------------------------------------------------------------------

    def test_10_1639_rows_start_from_the_state_and_are_still_checked(self):
        """
        Scenario 1.1639: ui.repeat(value=) draws the rows the state holds; what is sent is checked as any rows
        Given: ui.repeat("lines", [item (required), qty (number)], value=IfText.lines, max=4)
        When: the form is built; rows edited from it are sent with a bad quantity, then good ones; and value= is a text,
              a list of numbers, a list of dicts with an unknown key
        Then: the rows and their fields start from IfText.lines; the bad quantity is refused at that row's field and
              the handler does not run; the good rows reach it typed; each wrong value= is a TypeError
        """
        text = _text(ui.form(title="Lines", submit=IfText.save_lines, fields=[
            ui.repeat("lines", [ui.field("item", required=True), ui.field("qty", kind="number")], value=IfText.lines,
                      max=4)]).build(Build(page="t1if_lines", route="/t1if/lines")))
        self.assertIn("if_text.lines_rx_state_", text)
        # Moved by batch Q (1ja, G80): the row drawn once starts from the state's row of its own number.
        self.assertRegex(text, r'if_text\.lines_rx_state_\)?\s*\|\|\s*\[\]\)\[number_rx_state_\]',
                         "each row starts from the state's row of its number")
        ui.repeat("lines", [ui.field("item")], value=[{"item": "Paper"}])
        for wrong in ("Paper", [1, 2], [{"colour": "red"}]):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(TypeError, "value="):
                ui.repeat("lines", [ui.field("item")], value=wrong)

        async def steps(h):
            await (await h.send(IfText, "save_lines", values={
                "lines.0.item": "Paper", "lines.0.qty": "3", "lines.1.item": "Ink", "lines.1.qty": "x"})).wait_all()
            bad = await h.fields(State)
            await (await h.send(IfText, "save_lines", values={
                "lines.0.item": "Paper", "lines.0.qty": "3", "lines.1.item": "Ink", "lines.1.qty": "1"})).wait_all()
            return bad

        bad = _session(steps, route="/t1if/lines")
        self.assertEqual(bad["ui_invalid"].get("IfText.save_lines|lines.1.qty"), "Enter a number, such as 1250.50.")
        self.assertEqual(CREATED, [[{"item": "Paper", "qty": 3}, {"item": "Ink", "qty": 1}]])

    # -- G22 ------------------------------------------------------------------------------------------------------

    def test_11_1640_a_dialog_title_from_the_state(self):
        """
        Scenario 1.1640: ui.dialog's title may be a state value the check fills
        Given: NOTIFY, titled IfDialogs.notify_title, its body a text of the same value
        When: the orders page is built twice; and a dialog titled 12 or "" is declared
        Then: the dialog's title reads the state value (not a translated sentence); the dialog's id is the same in both
              builds; a title that is neither a sentence nor a state value is refused
        """
        first, second = _orders_page(), _orders_page()
        self.assertIn("if_dialogs.notify_title_rx_state_", first)
        self.assertNotIn('rfdsI18n.t("if_dialogs', first)
        self.assertEqual(_follow_id(first), _follow_id(second))
        for wrong in (12, ""):
            with self.subTest(wrong=wrong), self.assertRaises((TypeError, ValueError)):
                ui.dialog(wrong)

    # -- G33 ------------------------------------------------------------------------------------------------------

    def test_12_1641_a_handler_opens_a_dialog_as_its_follow_up(self):
        """
        Scenario 1.1641: ui.open_dialog(NOTIFY, 7) opens the dialog after the handler, with a button's rules
        Given: the orders page, NOTIFY in overlays=; Add returns ui.open_dialog(NOTIFY, 7)
        When: Add is pressed, then the dialog is sent with a note
        Then: NOTIFY's check ran with 7 and named the order in the title; the dialog is open holding [7]; its submit
              received 7 and the note (the check ran again with 7 first, as for a button), and the dialog closed
        """
        ident = _follow_id(_orders_page())

        async def steps(h):
            await (await h.send(IfDialogs, "add")).wait_all()
            opened = await h.fields(State)
            title = (await h.fields(IfDialogs))["notify_title"]
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"note": "called"})).wait_all()
            return opened, title, await h.fields(IfDialogs), await h.fields(State)

        opened, title, after, closed = _session(steps, route=ORDERS_ROUTE)
        self.assertEqual(CHECKED, [7, 7], "as it opened, and again as it was sent")
        self.assertEqual((opened["ui_asking"], title), (ident, "Tell the customer of order 7?"))
        self.assertEqual(after["told"], {"key": 7, "note": "called"})
        self.assertEqual(closed["ui_asking"], "")

    def test_13_1642_a_follow_up_never_takes_values_from_the_browser(self):
        """
        Scenario 1.1642: ui_dialog_next opens only what a handler of this tab left; a dialog not on the page opens nothing
        Given: the orders page; ELSEWHERE built in the overlays= of another page (it is registered, on that page only)
        When: State.ui_dialog_next is sent straight; add_elsewhere opens a dialog the page does not hold; add_nine opens
              NOTIFY for an order its check refuses; a load returns ui.open_dialog; open_dialog gets something else
        Then: the straight event opens nothing and runs no check; the dialog elsewhere opens nothing, says lex-app's
              standard sentence and logs an error naming it; the refused check is a toast and nothing opens; the load's
              and the wrong argument's are TypeErrors
        """
        ui.record(title="Elsewhere", sections=[ui.section("E", ui.text("Another page"))],
                  overlays=[ELSEWHERE]).build(Build(page="t1if_elsewhere", route="/t1if/elsewhere"))
        _orders_page()

        async def steps(h):
            await (await h.send(State, "ui_dialog_next")).wait_all()
            straight = (await h.fields(State))["ui_asking"]
            with self.assertLogs("lex.lex_app.reflex.ui", level="ERROR") as logged:
                await (await h.send(IfDialogs, "add_elsewhere")).wait_all()
            elsewhere = (await h.fields(State))["ui_asking"]
            await (await h.send(IfDialogs, "add_nine")).wait_all()
            return straight, elsewhere, logged.output, (await h.fields(State))["ui_asking"], _toasts(h)

        straight, elsewhere, logged, nine, toasts = _session(steps, route=ORDERS_ROUTE)
        self.assertEqual((straight, elsewhere, nine), ("", "", ""))
        self.assertEqual(CHECKED, [9], "only the handler's own follow-up ran the check")
        self.assertTrue(any("Somewhere else" in line for line in logged), logged)
        self.assertIn(CANNOT, toasts)
        self.assertIn("Order 9 has no contact.", toasts)
        with self.assertRaisesRegex(TypeError, "ui.open_dialog"):
            results.to_events([ui.open_dialog(NOTIFY, 1)])
        with self.assertRaisesRegex(TypeError, "ui.open_dialog"):
            ui.open_dialog("NOTIFY", 1)

    # -- G27 ------------------------------------------------------------------------------------------------------

    def test_14_1643_a_dialogs_boxes_come_from_its_check_and_are_counted_on_the_server(self):
        """
        Scenario 1.1643: ui.dialog(acknowledge=State.findings) draws a box per finding the check worked out
        Given: MERGE (check find, acknowledge IfDialogs.findings); order 1 has two findings
        When: Merge opens for order 1; it is sent with one box ticked, then with both
        Then: the server copied the two findings as it opened (ui_asking_ticks); one tick is refused at the boxes and
              merge does not run; both run it once with 1
        """
        FINDINGS[1] = ["Two files share a name.", "One file is empty."]
        text = _orders_page()
        ident = _opened_id(text)
        self.assertIn("ui_asking_ticks", text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[1]))
            opened = await h.fields(State)
            await (await h.send(State, "ui_dialog_submit", dialog=ident, values={dialogs.TICKS: ["0"]})).wait_all()
            one = (await h.fields(IfDialogs))["merged"], await h.fields(State)
            await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                values={dialogs.TICKS: ["0", "1"]})).wait_all()
            return opened, one, (await h.fields(IfDialogs))["merged"]

        opened, (merged_one, state_one), merged = _session(steps, route=ORDERS_ROUTE)
        self.assertEqual(opened["ui_asking_ticks"], FINDINGS[1])
        self.assertEqual(merged_one, [])
        self.assertEqual(state_one["ui_invalid"].get(f"IfDialogs.merge|{dialogs.TICKS}"), "Tick each box to continue.")
        self.assertEqual(merged, [1])

    def test_15_1644_a_changed_list_or_a_wrong_declaration_runs_nothing(self):
        """
        Scenario 1.1644: the boxes are those of the list the server copied; it changing makes the dialog stale
        Given: MERGE opened for order 1 with two findings
        When: a third finding appears before it is sent with both boxes ticked; order 2 has 51 findings; and
              acknowledge= is declared without check=, as a fixed text, and on ui.confirm as a state value
        Then: nothing runs and the dialog closes, saying it is no longer current; 51 findings keep it closed with
              lex-app's standard sentence; each wrong declaration is a TypeError naming acknowledge=
        """
        FINDINGS[1] = ["Two files share a name.", "One file is empty."]
        FINDINGS[2] = [f"Finding {n}" for n in range(51)]
        ident = _opened_id(_orders_page())

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=[1]))
            FINDINGS[1] = [*FINDINGS[1], "A third appeared."]
            await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                values={dialogs.TICKS: ["0", "1"]})).wait_all()
            stale = (await h.fields(State))["ui_asking"]
            with self.assertLogs("lex.lex_app.reflex.ui", level="ERROR"):
                await (await h.send(State, "ui_dialog", dialog=ident, args=[2]))
            return stale, (await h.fields(State))["ui_asking"], _toasts(h)

        stale, many, toasts = _session(steps, route=ORDERS_ROUTE)
        self.assertEqual((stale, many), ("", ""))
        self.assertIn(STALE, toasts)
        self.assertIn(CANNOT, toasts)
        with self.assertRaisesRegex(TypeError, "acknowledge="):
            ui.dialog("Merge", submit=IfDialogs.merge, acknowledge=IfDialogs.findings)
        with self.assertRaisesRegex(TypeError, "acknowledge="):
            ui.dialog("Merge", submit=IfDialogs.merge, check=IfDialogs.find, acknowledge="Each finding")
        with self.assertRaisesRegex(TypeError, "acknowledge="):
            ui.confirm("Merge these files?", acknowledge=IfDialogs.findings)

    def test_16_1645_a_reviews_summary_works_out_more_boxes(self):
        """
        Scenario 1.1645: ui.summary(acknowledge=[...]) adds a box per finding, counted by the review's key
        Given: a reviewed job with one fixed box whose summary returns two more
        When: the review opens; Confirm is pressed with two of the three ticked, then with all three; a summary with 51
              boxes opens
        Then: the review shows the three boxes; two ticked runs nothing and the review stays open; three runs the job
              once; 51 boxes are the summary's failure (a toast, no review); ui.summary(acknowledge=) of a non-text is
              a TypeError
        """
        async def scenario():
            async with testing.Harness(user="anna", token="tab1") as h:
                await h.open_tab()
                await (await h.send(jobparts.ReviewView, "open", dialog="t1if-review", job=REVIEW_JOB,
                                    args=["P-1"])).wait_all()
                shown = (await h.fields(jobparts.ReviewView))["acknowledge"]
                for index in (0, 1):
                    await (await h.send(jobparts.ReviewView, "tick", index=index, value=True))
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
                two = (await h.fields(jobparts.ReviewView))["asking"], list(SENT)
                await (await h.send(jobparts.ReviewView, "tick", index=2, value=True))
                await (await h.send(jobparts.ReviewView, "confirm")).wait_all()
                await asyncio.sleep(0.2)
                three = list(SENT)
                await (await h.send(jobparts.ReviewView, "open", dialog="t1if-review",
                                    job=f"{__name__}.IfReview.send_many", args=["P-2"])).wait_all()
                return shown, two, three, (await h.fields(jobparts.ReviewView))["asking"], h.outcomes

        shown, two, three, many, outcomes = asyncio.run(scenario())
        self.assertEqual(shown, ["I checked the amounts", "P-1 has a late payment", "P-1 has no contact"])
        self.assertEqual(two, ("t1if-review", []))
        self.assertEqual(three, ["P-1"])
        self.assertEqual(many, "")
        self.assertTrue(any(one.kind == "error" for one in outcomes))
        with self.assertRaisesRegex(TypeError, "acknowledge="):
            ui.summary(ui.fact("Plan", "P"), acknowledge=[1])

    def test_17_1646_ui_testing_fill_reaches_the_form_as_the_browser_would(self):
        """
        Scenario 1.1646: Harness.fill sends a form's values as the page does; a form no page built is ignored
        Given: the live form built
        When: fill is called for a handler that receives no form, and ui_form_live is sent for an unknown form id
        Then: fill raises a ValueError saying to build the form's page; the unknown id runs nothing and changes nothing
        """
        _live_page()

        async def steps(h):
            with self.assertRaisesRegex(ValueError, "page"):
                await h.fill(IfDialogs.load_opens, {})
            await (await h.send(State, "ui_form_live", form="nowhere.Nothing.at_all", values={"region": "Asia"},
                                start=False)).wait_all()
            return await h.fields(State)

        after = _session(steps)
        self.assertEqual(SEEN, [])
        self.assertEqual(after["ui_missing"], {})

    def test_18_1647_a_wizard_lists_whats_missing_up_to_its_open_step(self):
        """
        Scenario 1.1647: in a wizard, the missing line names the required fields of the steps reached
        Given: a two-step form with missing=True: step one needs "name", step two needs "iban"
        When: the form starts empty
        Then: ui_missing holds only "name": the second step is not open yet
        """
        ui.form(title="Steps", submit=IfLive.wizard_create, missing=True, steps=[
            ui.step("Who", fields=[ui.field("name", required=True)]),
            ui.step("Bank", fields=[ui.field("iban", required=True)])]).build(
            Build(page="t1if_steps", route="/t1if/steps"))

        async def steps(h):
            await h.fill(IfLive.wizard_create, {"name": "", "iban": ""}, start=True)
            return (await h.fields(State))["ui_missing"].get("IfLive.wizard_create")

        self.assertEqual(_session(steps, route="/t1if/steps"), ["name"])
