"""lex.ui batch Q: a job's own words, rules across fields in "Still missing:", a repeat's rows drawn from a list.

Intent: what runs on a page must be named by its own words -- the hold, the working line, the greyed buttons and the
refusals say what the job is ("Sending the plan is running."), not the label of whichever button happened to run it
first. A form's rules across fields ("a deadline after the date") must be judged by the server like any field: at the
press they stop the handler and are marked at their field, and as the person types they join the "Still missing:"
line after the empty fields -- never judged on a value that is empty or wrong by its own rules. A ``ui.repeat``'s rows
must not each be drawn into the compiled page: the page weighs the same for 20 rows or 500, the row is drawn once for
the rows the browser lists, and every check stays the server's -- per-row problems, the cap, ``on_change=`` per row,
``needs=``, drafts -- with rows numbered past the cap (added and removed) read as any other.

A regression brings back what the internal tool had to keep raw. Data in these tests is invented (plans, meetings).
Cluster 1ja -- scenarios 1.2126-1.2132. Type: U (Reflex's own event processor through ui.testing; parts built and
compiled; node checks the compiled page).
Covers: lex/lex_app/reflex/ui/handlers.py and runs.py (words=), lex/lex_app/reflex/ui/forms.py (Check, failing, crossed,
receive, _missing), lex/lex_app/reflex/ui/pages/forms.py (ui.check, checks=, missing_line, Repeat.control drawn from
the browser's list, _RowLoop, _Numbered, job_progress), lex/lex_app/reflex/ui/drafts.py (rows past the cap).
Run: python -m lex pytest lex/test_project/tests/init/test_1ja_ui_batch_q.py -v
"""

from __future__ import annotations

import asyncio
import datetime
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SAVED: list = []
SEEN: list = []
GO = threading.Event()


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _session(steps, route, user="anna", token="tab-ja"):
    async def scenario():
        async with testing.Harness(user=user, token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route.split("?")[0])).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


def _node_check(code: str) -> None:
    node = shutil.which("node")
    if node is None:
        pytest.skip("node is not installed")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "page.mjs"
        path.write_text(code)
        subprocess.run([node, "--check", str(path)], capture_output=True, text=True, check=True, timeout=30)


async def _held(h) -> dict:
    deadline = time.monotonic() + 5
    while not dict((await h.fields(State))["ui_exclusive"]) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)
    return dict((await h.fields(State))["ui_exclusive"])


# -- G78: a job's own words --------------------------------------------------------------------------------------------

class JaDesk(ui.State):
    """A plan sent to its readers: one at a time on its page, named by its own words."""

    @ui.job(exclusive=True, words="Sending the plan")
    def send_plan(self):
        GO.wait(5)
        yield ui.progress(1.0, "Sent")

    @ui.job(limit=1, words="Exporting the readers")
    def export_readers(self, region: str):
        GO.wait(5)
        yield ui.progress(1.0, "Exported")

    @ui.action
    def approve(self):
        SEEN.append("approve")

    @ui.custom
    async def peek(self):
        SEEN.append(("words", await ui.hold.words(self)))

    @ui.action(exclusive=True, words="Checking the plan")
    def check_plan(self):
        SEEN.append("checked")


DESK = "/t1ja/desk"


class TestCluster01ja_JobWords(SimpleTestCase):
    """1.2126: @ui.job(words=) names the job wherever it is named."""

    def setUp(self) -> None:
        SEEN.clear()
        GO.clear()

    def test_1_2126_a_job_says_its_own_words_not_its_first_buttons(self) -> None:
        """
        Scenario 1.2126: @ui.job(words="Sending the plan", exclusive=True), @ui.job(limit=1, words=...)
        Given: a page whose first button running the job says "Send", and a job limited to one run
        When:  the page is built; the job runs while Approve is pressed and raw code asks what holds the page; the
               limited job is started twice; words= is declared empty, too long, or not text
        Then:  the hold, ui.hold.words and the refusal say "Sending the plan", never "Send"; the job's bar names it so;
               the limited job's refusal says "Exporting the readers is running."; an exclusive action takes words=
               too; a bad words= is refused when declared
        """
        page = ui.record(title="Plan", sections=[ui.section("Plan", ui.text("Spring plan"),
                                                             ui.job_progress(JaDesk.send_plan))],
                         actions=[ui.button("Send", JaDesk.send_plan),
                                                 ui.button("Export", JaDesk.export_readers, "north"),
                                                 ui.button("Check", JaDesk.check_plan)])
        self.assertIn("Sending the plan", _text(page.build(Build(page="t1ja_desk", route=DESK))), "the job's bar")

        async def steps(h):
            running = await h.send(JaDesk, "send_plan")
            held = await _held(h)
            await (await h.send(JaDesk, "approve")).wait_all()
            refused = _toasts(h)
            await (await h.send(JaDesk, "peek")).wait_all()
            GO.set()
            await running.wait_all()
            GO.clear()
            first = await h.send(JaDesk, "export_readers", region="north")
            await asyncio.sleep(0.3)
            await (await h.send(JaDesk, "export_readers", region="south")).wait_all()
            limited = _toasts(h)
            GO.set()
            await first.wait_all()
            return held, refused, limited

        held, refused, limited = _session(steps, DESK)
        self.assertEqual(held.get("words"), "Sending the plan")
        self.assertNotIn("approve", SEEN)
        self.assertTrue(any("Sending the plan is running" in one for one in refused), refused)
        self.assertFalse(any(one.startswith("Send is running") for one in refused))
        self.assertIn(("words", "Sending the plan"), SEEN)
        self.assertTrue(any("Exporting the readers is running" in one for one in limited), limited)
        for wrong in ("", "   ", "x" * 121, "Two\nlines", 3):
            with self.assertRaises(TypeError):
                ui.job(words=wrong)
            with self.assertRaises(TypeError):
                ui.action(words=wrong)


# -- G79: rules across fields ------------------------------------------------------------------------------------------

def _after(values):
    return values["deadline"] > values["held_on"]


def _titled(values):
    return not values["sent"] or all(row["title"] for row in values["items"])


def _broken(values):
    raise RuntimeError("the rule's own mistake")


class JaMeeting(ui.State):
    """A meeting: its day, the deadline for replies after it, its items; a draft needs only the subject."""

    @ui.action
    def plan_meeting(self, values):
        SAVED.append(("plan", values["held_on"], values["deadline"]))

    @ui.action
    def save_draft(self, values):
        SAVED.append(("draft", values["subject"]))

    @ui.action
    def check_dates(self, values):
        SAVED.append(("dates", values["deadline"]))

    @ui.action
    def plan_part(self, values):
        SAVED.append(("part", values["deadline"]))

    @ui.action
    def plan_broken(self, values):
        SAVED.append(("broken", values))


MEETING = "/t1ja/meeting"
AFTER = ui.check("A deadline after the meeting", _after, fields=["deadline", "held_on"])
TITLED = ui.check("A title for each item that is sent", _titled, fields=["sent", "items"])


def meeting_form(**extra):
    return ui.form(title="Meeting", submit=JaMeeting.plan_meeting, fields=[
        ui.field("subject", required=True), ui.field("held_on", kind="date", required=True),
        ui.field("deadline", kind="date", required=True), ui.field("sent", kind="bool"),
        ui.repeat("items", [ui.field("title"), ui.field("minutes", kind="number")], min=0)],
        checks=[AFTER, TITLED], missing=True,
        buttons=[ui.button("Save draft", JaMeeting.save_draft, needs=["subject"]),
                 ui.button("Check the dates", JaMeeting.check_dates, needs=["held_on", "deadline"])], **extra)


FILLED = {"subject": "Spring review", "held_on": "2027-03-10", "deadline": "2027-03-01", "sent": "",
          "items.0.title": "Budget", "items.0.minutes": "20"}


class TestCluster01ja_Rules(SimpleTestCase):
    """1.2127-1.2128: ui.check -- judged by the server at the press and in the live "Still missing:" line."""

    def setUp(self) -> None:
        SAVED.clear()

    def test_1_2127_a_rule_across_fields_stops_the_press_at_its_field(self) -> None:
        """
        Scenario 1.2127: ui.form(checks=[ui.check(words, holds, fields=[...])]) at the press
        Given: a meeting whose deadline must come after its day, and whose sent items each need a title
        When:  it is sent with the deadline before the day; with the deadline after it; with an item without a title
               while "sent" is ticked; "Save draft" (needs the subject) and "Check the dates" (needs both dates) are
               pressed on the wrong dates; ui.fields(checks=) is sent the same; a rule that raises is sent
        Then:  the wrong dates are marked at the deadline in the rule's words and the handler does not run; right dates
               run it; the untitled sent item is marked at "sent"; the draft runs (it needs neither date) but the
               dates' button is stopped; ui.fields judges the same; the raising rule takes nothing
        """
        meeting_form().build(Build(page="t1ja_meeting", route=MEETING))
        ui.fields([ui.field("held_on", kind="date"), ui.field("deadline", kind="date")], submit=JaMeeting.plan_part,
                  checks=[AFTER]).build(Build(page="t1ja_part", route="/t1ja/part"))
        ui.form(title="Broken", submit=JaMeeting.plan_broken, fields=[ui.field("held_on", kind="date")],
                checks=[ui.check("A day that can be judged", _broken, fields=["held_on"])]).build(
            Build(page="t1ja_broken", route="/t1ja/broken"))

        async def steps(h):
            out = {}
            await (await h.send(JaMeeting, "plan_meeting", values=FILLED)).wait_all()
            out["wrong"] = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(JaMeeting, "plan_meeting", values={**FILLED, "deadline": "2027-03-20"})).wait_all()
            untitled = {**FILLED, "deadline": "2027-03-20", "sent": "on", "items.3.title": "",
                        "items.3.minutes": "5"}
            await (await h.send(JaMeeting, "plan_meeting", values=untitled)).wait_all()
            out["untitled"] = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(JaMeeting, "save_draft", values=FILLED)).wait_all()
            await (await h.send(JaMeeting, "check_dates", values=FILLED)).wait_all()
            out["dates"] = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(JaMeeting, "plan_part", values={"held_on": "2027-03-10",
                                                                 "deadline": "2027-03-01"})).wait_all()
            out["part"] = dict((await h.fields(State))["ui_invalid"])
            with self.assertLogs("lex.lex_app.reflex.ui.forms", level="ERROR"):
                await (await h.send(JaMeeting, "plan_broken", values={"held_on": "2027-03-10"})).wait_all()
            out["broken"] = dict((await h.fields(State))["ui_invalid"])
            return out

        out = _session(steps, MEETING)
        self.assertEqual(out["wrong"].get("JaMeeting.plan_meeting|deadline"), "A deadline after the meeting")
        self.assertNotIn("JaMeeting.plan_meeting|held_on", out["wrong"])
        self.assertEqual(out["untitled"].get("JaMeeting.plan_meeting|sent"), "A title for each item that is sent")
        self.assertEqual(out["dates"].get("JaMeeting.plan_meeting|deadline"), "A deadline after the meeting")
        self.assertEqual(out["part"].get("JaMeeting.plan_part|deadline"), "A deadline after the meeting")
        self.assertEqual(out["broken"].get("JaMeeting.plan_broken|held_on"), "A day that can be judged")
        self.assertEqual(SAVED, [("plan", datetime.date(2027, 3, 10), datetime.date(2027, 3, 20)),
                                 ("draft", "Spring review")])

    def test_1_2128_a_rule_joins_the_live_still_missing_line(self) -> None:
        """
        Scenario 1.2128: ui.form(missing=True, checks=[...]) as the person types
        Given: the meeting form, built
        When:  the person fills it in with no deadline; with a deadline before the day; with a deadline that is no
               date; with the deadline after the day; rules are declared naming a field the form lacks, with a function
               not taking the values, without words, and checks= holding something else
        Then:  the line lists the empty deadline alone (no rule judged on an empty field), then the rule's key after
               the empty fields, nothing for a deadline wrong by its kind (its own problem), nothing once kept; the built
               line words the rule with its own words; each wrong declaration is refused
        """
        text = _text(meeting_form().build(Build(page="t1ja_meeting", route=MEETING)))
        self.assertIn("A deadline after the meeting", text)
        self.assertIn("check.0", text)

        async def steps(h):
            lines = []
            await h.fill(JaMeeting.plan_meeting, {**FILLED, "deadline": ""}, start=True)
            for deadline in ("", "2027-03-01", "soon", "2027-03-20"):
                await h.fill(JaMeeting.plan_meeting, {**FILLED, "subject": "", "deadline": deadline})
                lines.append(list(dict((await h.fields(State))["ui_missing"]).get("JaMeeting.plan_meeting", [])))
            return lines

        lines = _session(steps, MEETING)
        self.assertEqual(lines, [["subject", "deadline"], ["subject", "check.0"], ["subject"], ["subject"]])
        with self.assertRaisesRegex(PageError, "budget"):
            ui.form(title="Meeting", submit=JaMeeting.plan_part, fields=[ui.field("deadline", kind="date")],
                    checks=[ui.check("A budget", lambda values: True, fields=["budget"])]).build(
                Build(page="t1ja_wrong", route="/t1ja/wrong"))
        with self.assertRaises(TypeError):
            ui.check("A deadline", lambda: True, fields=["deadline"])
        with self.assertRaises(TypeError):
            ui.check("", _after, fields=["deadline"])
        with self.assertRaises(TypeError):
            ui.check("A deadline", _after, fields=[])
        with self.assertRaises(TypeError):
            ui.form(title="Meeting", submit=JaMeeting.plan_part, fields=[ui.field("deadline")], checks=[_after])


# -- G80: a repeat's rows drawn from the browser's list ----------------------------------------------------------------

class JaAgenda(ui.State):
    """An agenda of many items, each with its own kinds of field."""

    @ui.action
    def save_few(self, values):
        SAVED.append(len(values["items"]))

    @ui.action
    def save_many(self, values):
        SAVED.append(len(values["items"]))

    @ui.action
    def save_rows(self, values):
        SAVED.append([row["topic"] for row in values["items"]])

    @ui.action
    def keep_rows(self, values):
        SAVED.append(("kept", [row["topic"] for row in values["items"]]))

    @ui.action
    def item_changed(self, row, values):
        SEEN.append((row, values["items"][row]["topic"]))


ROW = [ui.field("topic", required=True, max_length=80), ui.field("due", kind="date"), ui.field("cost", kind="money"),
       ui.field("room", options=["North", "South"]), ui.field("led", kind="bool"),
       ui.field("why", visible_when=("room", "South")), ui.field("starts", kind="datetime"),
       ui.field("tags", kind="choices", options=["budget", "people"]), ui.field("notes", lines=3)]


def agenda(handler, most, **extra):
    return ui.form(title="Agenda", submit=handler, fields=[
        ui.field("subject"), ui.repeat("items", ROW, max=most, grow=True)], missing=True, **extra)


def _compiled(form, name):
    from lex.lex_app.reflex.ui import forms as rules

    built = form.build(Build(page=name, route=f"/t1ja/{name}"))
    hooks = built._get_all_hooks()
    _, code = compile_page(f"/t1ja/{name}", built)
    rules._RECEIVES.pop(rules.ident(form.submit), None)
    return code, hooks


class TestCluster01ja_RepeatDrawn(SimpleTestCase):
    """1.2129-1.2131: ui.repeat draws one row for the rows the browser lists; every check stays the server's."""

    def setUp(self) -> None:
        SAVED.clear()
        SEEN.clear()

    def test_1_2129_a_repeat_weighs_the_same_for_twenty_rows_or_five_hundred(self) -> None:
        """
        Scenario 1.2129: ui.repeat("items", [...nine kinds...], max=20 / max=500), compiled
        Given: an agenda whose rows hold text, a date, money, a choice, a box, a dependent field, a date and time,
               several choices and a text area
        When:  the page is compiled with max=20 and with max=500, and with a draft
        Then:  the two pages differ by less than 1 KB (each row slot used to add tens of KB); the row is drawn once; no
               hook outside the browser's loop reads the row; the page is JavaScript node can parse
        """
        few, _ = _compiled(agenda(JaAgenda.save_few, 20), "t1ja_few")
        many, hooks = _compiled(agenda(JaAgenda.save_many, 500), "t1ja_many")
        drafted, draft_hooks = _compiled(agenda(JaAgenda.save_rows, 500, draft=True), "t1ja_drafted")
        self.assertLess(abs(len(many.encode()) - len(few.encode())), 1024)
        self.assertLess(len(many.encode()), 400_000)
        self.assertEqual(many.count('"data-lex-row"'), 1, "the row is drawn once, for every row")
        for code, held in ((many, hooks), (drafted, draft_hooks)):
            loop = re.search(r"Array\.prototype\.map\.call\([^,]*,\(\((number\w*),", code)
            self.assertIsNotNone(loop, "the rows are drawn by the browser's loop")
            outside = [one for one in held if loop.group(1) in one]
            self.assertEqual(outside, [], "a hook outside the loop would read a row that is not there")
            _node_check(code)

    def test_1_2130_each_row_drawn_is_named_by_its_own_number(self) -> None:
        """
        Scenario 1.2130: the compiled row of ui.repeat
        Given: the agenda compiled with max=20
        When:  its row is read
        Then:  each field is sent as items.<the row's number>.<field>, its problem is looked up by that name, its draft
               by that name; no quoted text keeps the placeholder; Add is greyed by the count of rows shown, not by
               the numbers used, and grow= adds while fewer than 20 rows show
        """
        from lex.lex_app.reflex.ui.pages import forms as page_forms

        code, _ = _compiled(agenda(JaAgenda.save_rows, 20, draft=True), "t1ja_rows")
        number = re.search(r"Array\.prototype\.map\.call\([^,]*,\(\((number\w*),", code).group(1)
        each = f'"items."+String({number})+"'
        for name in ("topic", "due", "cost", "room", "led", "why", "starts", "tags", "notes"):
            self.assertIn(f'{each}.{name}"', code, name)
        self.assertIn(f'"JaAgenda.save_rows|items."+String({number})+".topic"', code)
        self.assertIn(f'hasOwnProperty.call(d, "items."+String({number})+".topic")', code)
        # Only a ref's name (Reflex's, outside the loop, shared by the rows) may keep the placeholder.
        quoted = [one for one in re.findall(r'"(?:[^"\\\n]|\\.)*"', code) if page_forms.ROW_SLOT in one]
        self.assertEqual([one for one in quoted if not one.startswith('"ref_')], [])
        self.assertRegex(code, r"\.length >= 20\)")
        self.assertRegex(code, r"rows\.length < 20")

    def test_1_2131_rows_numbered_past_the_cap_are_checked_as_any(self) -> None:
        """
        Scenario 1.2131: the server's checks of rows the browser numbered as they were added and removed
        Given: an agenda of at most 3 items, built (with a row's on_change=)
        When:  rows 4, 37 and 912 are sent; row 37 without its topic; a fourth row; "Keep" (needs the subject) with a
               bad cost; a change of row 912's topic in the live form
        Then:  the three rows arrive in order; the missing topic is marked at items.37.topic; four rows are refused
               "At most 3 rows."; the side button is stopped by the cost's kind at its row; on_change runs for row
               912's place (2); the compiled Add is greyed by the rows shown
        """
        changing = [ui.field("topic", required=True, on_change=JaAgenda.item_changed), ui.field("cost", kind="money")]
        form = ui.form(title="Agenda", submit=JaAgenda.save_rows, fields=[
            ui.field("subject"), ui.repeat("items", changing, max=3)],
            buttons=[ui.button("Keep", JaAgenda.keep_rows, needs=["subject"])])
        built = form.build(Build(page="t1ja_three", route="/t1ja/three"))
        self.assertIn(".length >= 3)", str(built))
        rows = {"subject": "Spring", "items.4.topic": "Budget", "items.37.topic": "Rooms", "items.912.topic": "Close"}

        async def steps(h):
            out = {}
            await (await h.send(JaAgenda, "save_rows", values=rows)).wait_all()
            await (await h.send(JaAgenda, "save_rows", values={**rows, "items.37.topic": "",
                                                              "items.37.cost": "12"})).wait_all()
            out["untitled"] = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(JaAgenda, "save_rows", values={**rows, "items.950.topic": "More"})).wait_all()
            out["four"] = dict((await h.fields(State))["ui_invalid"])
            await (await h.send(JaAgenda, "keep_rows", values={**rows, "items.37.cost": "twelve"})).wait_all()
            out["kept"] = dict((await h.fields(State))["ui_invalid"])
            await h.fill(JaAgenda.save_rows, rows, start=True)
            await h.fill(JaAgenda.save_rows, {**rows, "items.912.topic": "Closing"})
            return out

        out = _session(steps, "/t1ja/three")
        self.assertEqual(SAVED[0], ["Budget", "Rooms", "Close"])
        self.assertEqual(out["untitled"].get("JaAgenda.save_rows|items.37.topic"), "Enter a value.")
        self.assertEqual(out["four"].get("JaAgenda.save_rows|items"), "At most 3 rows.")
        self.assertIn("JaAgenda.save_rows|items.37.cost", out["kept"])
        self.assertNotIn(("kept", ["Budget", "Rooms", "Close"]), SAVED)
        self.assertEqual(SEEN, [(2, "Closing")])


class TestCluster01ja_Docs(SimpleTestCase):
    """1.2132: the docs name what batch Q added."""

    def test_1_2132_the_docs_name_each_new_part(self) -> None:
        """
        Scenario 1.2132: lex.ui's docstring and the docs pages
        Given: the repository's docs
        When:  they are read
        Then:  lex.ui names ui.check and words=; the forms page names ui.check, checks= and that a repeat's rows are
               drawn from the browser's list (no page weight per row); the jobs page names words=
        """
        root = Path(__file__).resolve().parents[4]
        lex_ui = (root / "lex" / "ui.py").read_text()
        for word in ("ui.check", "words="):
            self.assertIn(word, lex_ui)
        forms = (root / "docs_site" / "content" / "let-people-act" / "forms.md").read_text()
        for word in ("ui.check(", "checks=", "drawn once"):
            self.assertIn(word, forms)
        self.assertNotIn("Each row is drawn in the page", forms)
        jobs = (root / "docs_site" / "content" / "long-running-work" / "jobs.md").read_text()
        self.assertIn("words=", jobs)


# -- G81: viewing the app as someone else ------------------------------------------------------------------------------

PEOPLE = {"anna": "Anna Berg", "sam": "Sam Ortiz"}
GRANTED = {"on": True}
SUPPORT = {"realm_access": {"roles": ["support"]}}


def may_view_as(user, person):
    if not GRANTED["on"]:
        return False
    return True if "support" in user.roles else "Only support may view the app as someone."


class NotesApi:
    """A stand-in for lex-app's API: what was asked of it."""

    def __init__(self):
        self.calls = []

    def list(self, model, **kwargs):
        self.calls.append(("list", model))
        return []

    def create(self, model, data):
        self.calls.append(("create", model))
        return {"id": 1}


class JaSupport(ui.State):
    """A support desk: its staff view the app as the person who asked for help."""

    @ui.action(while_viewing=True)
    def view_as(self, who: str):
        ui.view_as.begin(self, ui.Person(who, PEOPLE.get(who, who)))

    @ui.action(while_viewing=True)
    def stop_viewing(self):
        ui.view_as.end(self)

    @ui.load
    def read(self):
        acting = ui.view_as.person()
        self.api.list("Note")
        SEEN.append(("read", self.user.id, self.user.roles, acting.id if acting else None))

    @ui.action
    def rename(self):
        SEEN.append("rename")

    @ui.job
    def export(self):
        SEEN.append("export")

    @ui.action(while_viewing=True)
    def note(self):
        self.api.create("Note", {"text": "Called back."})
        SEEN.append("noted")


SUPPORT_PAGE = "/t1ja/support"


class TestCluster01ja_ViewAs(SimpleTestCase):
    """1.2133-1.2134: ui.view_as -- an acting person who never widens what the signed-in person may do."""

    def setUp(self) -> None:
        from lex.lex_app.reflex.ui import viewing

        SEEN.clear()
        GRANTED["on"] = True
        ui.view_as(may=may_view_as)
        self.addCleanup(viewing.forget)

    def test_1_2133_viewing_as_someone_reads_as_them_and_changes_nothing(self) -> None:
        """
        Scenario 1.2133: ui.view_as(may=), ui.view_as.begin/end/person(), @ui.action(while_viewing=True)
        Given: a support desk whose staff (the "support" role) may view the app as another person
        When:  sam (support) begins viewing as anna; a load reads; an action, a job and an API write are tried; sam
               ends the view and they are tried again
        Then:  while viewing the load runs as sam -- sam's id, roles and token -- with anna as the acting person, its
               API read goes through; the action and the job are refused in words without running; the write through
               self.api is refused before it reaches the API; the browser shows anna's name only; after the end
               nobody acts for sam and the action runs
        """
        api = NotesApi()

        async def steps(h):
            out = {}
            await (await h.send(JaSupport, "view_as", who="anna")).wait_all()
            out["shown"] = (await h.fields(State))["ui_viewing"]
            await (await h.send(JaSupport, "read")).wait_all()
            await (await h.send(JaSupport, "rename")).wait_all()
            await (await h.send(JaSupport, "export")).wait_all()
            await (await h.send(JaSupport, "note")).wait_all()
            out["refused"] = _toasts(h)
            await (await h.send(JaSupport, "stop_viewing")).wait_all()
            out["after"] = (await h.fields(State))["ui_viewing"]
            await (await h.send(JaSupport, "read")).wait_all()
            await (await h.send(JaSupport, "rename")).wait_all()
            return out

        async def scenario():
            async with testing.Harness(user="sam", token="tab-ja-view", claims=SUPPORT, api=api) as h:
                await h.open_tab(SUPPORT_PAGE)
                return await steps(h)

        out = asyncio.run(scenario())
        self.assertEqual(out["shown"], "Anna Berg")
        self.assertEqual(SEEN[0], ("read", "sam", ["support"], "anna"), "the signed-in person decides; anna acts")
        self.assertEqual(sum("nothing can be changed" in one for one in out["refused"]), 3, out["refused"])
        self.assertNotIn("export", SEEN)
        self.assertNotIn("noted", SEEN)
        self.assertNotIn(("create", "Note"), api.calls, "a write while viewing never reaches the API")
        self.assertIn(("list", "Note"), api.calls)
        self.assertEqual(out["after"], "")
        self.assertEqual(SEEN[1:], [("read", "sam", ["support"], None), "rename"])

    def test_1_2134_the_acting_person_never_widens_anything(self) -> None:
        """
        Scenario 1.2134: who may view as whom, and where a view belongs
        Given: the support desk
        When:  ben (no support role) tries to view as anna; sam tries to view as himself; sam views as anna and opens
               a second tab; another person signs in on sam's tab; sam views as anna again and his role is revoked;
               ui.Person is given an empty id; may= is declared without the person; a second module declares it
        Then:  ben is refused in the rule's words and acts as himself; sam as himself is refused; the second tab acts
               for nobody (a view belongs to its tab); the person signing in finds no view and no name shown; once
               revoked, a read runs with nobody acting and a write is refused until the view ends, which still runs;
               the wrong declarations are refused
        """
        async def scenario():
            async with testing.Harness(user="ben", token="tab-ja-ben", api=NotesApi()) as ben:
                await ben.open_tab(SUPPORT_PAGE)
                await (await ben.send(JaSupport, "view_as", who="anna")).wait_all()
                await (await ben.send(JaSupport, "read")).wait_all()
                refused_ben = _toasts(ben)
            async with testing.Harness(user="sam", token="tab-ja-sam", claims=SUPPORT, api=NotesApi()) as h:
                await h.open_tab(SUPPORT_PAGE)
                await (await h.send(JaSupport, "view_as", who="sam")).wait_all()
                refused_self = _toasts(h)
                await (await h.send(JaSupport, "view_as", who="anna")).wait_all()
                two = h.tab()
                await two.open_tab(SUPPORT_PAGE)
                await (await two.send(JaSupport, "read")).wait_all()
                h.sign_in("ben", api=NotesApi())
                await (await h.send(State, "ui_open", page=SUPPORT_PAGE)).wait_all()
                shown_ben = (await h.fields(State))["ui_viewing"]
                await (await h.send(JaSupport, "read")).wait_all()
                h.sign_in("sam", claims=SUPPORT, api=NotesApi())
                await (await h.send(JaSupport, "view_as", who="anna")).wait_all()
                GRANTED["on"] = False
                h.results.clear()
                await (await h.send(JaSupport, "read")).wait_all()
                await (await h.send(JaSupport, "rename")).wait_all()
                revoked = _toasts(h)
                await (await h.send(JaSupport, "stop_viewing")).wait_all()
                await (await h.send(JaSupport, "rename")).wait_all()
                return refused_ben, refused_self, shown_ben, revoked

        refused_ben, refused_self, shown_ben, revoked = asyncio.run(scenario())
        self.assertIn("Only support may view the app as someone.", refused_ben)
        self.assertTrue(any("already" in one for one in refused_self), refused_self)
        self.assertEqual(SEEN[0], ("read", "ben", [], None))
        self.assertEqual(SEEN[1], ("read", "sam", ["support"], None), "another tab of sam acts for nobody")
        self.assertEqual(shown_ben, "")
        self.assertEqual(SEEN[2], ("read", "ben", [], None), "the person signing in on the tab finds no view")
        self.assertEqual(SEEN[3], ("read", "sam", ["support"], None), "revoked: a read acts for nobody")
        # Review Q, Q-1/Q-4: a view no longer granted ends -- the write is told so (was "no longer view").
        self.assertTrue(any("has ended" in one for one in revoked), revoked)
        self.assertEqual(SEEN[4:], ["rename"], "the write ran only after the view ended")
        with self.assertRaises(TypeError):
            ui.Person("", "Nobody")
        with self.assertRaises(TypeError):
            ui.view_as(may=lambda user: True)
        from lex.lex_app.reflex.ui import viewing

        with self.assertRaises(ValueError):
            viewing._DECLARED = viewing.Declared(may_view_as, False, "another.module")
            ui.view_as(may=may_view_as)


# -- G82 / G83: a user menu entry that opens a dialog, a button in the banner ------------------------------------------

class JaAccount(ui.State):
    """The person's own account: a new password, chosen in a dialog."""

    @ui.action
    def change_password(self, values):
        SAVED.append("password")

    @ui.action(requires=ui.edit("lex_app.Setting"))
    def reset_all(self):
        SAVED.append("reset")


PASSWORD = ui.dialog("Choose a new password", fields=[ui.field("password", required=True)],
                     submit=JaAccount.change_password)


def _frame_case():
    from lex.test_project.tests.init import test_1eb_ui_frame_nav as nav

    return nav.FrameCase


class TestCluster01ja_FrameParts(_frame_case()):
    """1.2135: ui.frame(user_menu=[ui.button(..., opens=)]) and ui.frame(banner_action=)."""

    def test_1_2135_the_user_menu_opens_a_dialog_and_the_banner_holds_a_button(self) -> None:
        """
        Scenario 1.2135: a user menu entry that opens a dialog; a button in the banner
        Given: a frame whose user menu holds a link, a button opening a dialog and a guarded button; whose banner says
               ui.view_as.said with an "Exit" button
        When:  a page is compiled; the frame's entries are listed; wrong parts are declared
        Then:  the menu entries and the dialog are in the page, the banner's button and the viewing words too; the
               guarded entry is decided by its handler's requires= on the server; a text in the user menu, two banner
               buttons and a banner button without a banner are refused
        """
        from lex.lex_app.reflex.ui.pages import declare, frame

        @ui.page("/t1ja/home", nav="Home")
        def home():
            return ui.record(title="Home", sections=[ui.section("About", ui.text("All about it."))])

        ui.frame(nav={"Home": []}, user_menu=[ui.link("Account", to=home),
                                              ui.button("Change password", opens=PASSWORD),
                                              ui.button("Reset everything", JaAccount.reset_all)],
                 banner=ui.message(ui.view_as.said), banner_action=ui.button("Exit", JaSupport.stop_viewing))
        declare.finalize()
        _, module = compile_page("/t1ja/home", self.page_named("/t1ja/home")())
        for expected in ("Change password", "Choose a new password", "Reset everything", "Exit",
                         "Viewing the app as {name}", "ui_viewing"):
            self.assertIn(expected, module, expected)
        keys = {one.key: one for one in frame.entries()}
        self.assertIn("lex_app.Setting", str(keys[frame.link_key("user_menu", 2)].guard))
        self.assertIn(frame.link_key("banner_action", 0), keys)
        with self.assertRaises(TypeError):
            ui.frame(user_menu=[ui.text("Hello")])
        with self.assertRaises(TypeError):
            ui.frame(banner=ui.message("Maintenance tonight."),
                     banner_action=[ui.button("Exit", JaSupport.stop_viewing), ui.button("More", JaSupport.note)])
        with self.assertRaises(ValueError):
            ui.frame(banner_action=ui.button("Exit", JaSupport.stop_viewing))


class TestCluster01ja_DocsViewAs(SimpleTestCase):
    """1.2136: the docs name ui.view_as, the user menu's buttons and the banner's."""

    def test_1_2136_the_docs_name_viewing_as_someone_and_the_frames_buttons(self) -> None:
        """
        Scenario 1.2136: lex.ui's docstring and the docs pages
        Given: the repository's docs
        When:  they are read
        Then:  lex.ui names ui.view_as, ui.Person, while_viewing= and banner_action=; the docs pages name
               ui.view_as, while_viewing=True, banner_action= and a user menu button opening a dialog
        """
        root = Path(__file__).resolve().parents[4]
        lex_ui = (root / "lex" / "ui.py").read_text()
        for word in ("ui.view_as", "ui.Person", "while_viewing=", "banner_action="):
            self.assertIn(word, lex_ui)
        pages = "\n".join(one.read_text() for one in (root / "docs_site" / "content").rglob("*.md"))
        for word in ("ui.view_as(", "while_viewing=True", "banner_action=", "opens=PASSWORD"):
            self.assertIn(word, pages)
