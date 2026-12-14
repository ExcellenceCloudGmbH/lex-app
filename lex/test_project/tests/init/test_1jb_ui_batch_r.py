"""lex.ui batch R: Enter in a dialog, one handler for several dialogs, a job's refusal in its dialog, a switch for one chip.

Intent: a dialog must be able to keep Enter in a text field from sending it, as a form can (G87). Several dialogs of
one shape must be able to share one handler, which learns which dialog it runs for from the server -- never from a
value the browser sends -- so five same-shaped dialogs need no five one-line wrappers (G88). A dialog whose save has a
slow step off the tab's lock (an ``@ui.job``) must be able to refuse into the open dialog, which keeps what was typed,
and close only when the job is done -- and only the opening that sent it (G89). A table's switch must be able to
belong to one chip ("Show closed" for the open queue only), the handler reading it off elsewhere, and an empty table
must be able to say how many rows the switch hides ("No open requests" / "3 closed hidden"), counted by the server
(G90).

Data in these tests is invented (plans, offices, requests). Cluster 1jb -- scenarios 1.2157-1.2163. Type: U (Reflex's
own event processor through ui.testing; parts built).
Covers: lex/lex_app/reflex/ui/pages/dialogs.py (``enter_submits=``, ``name=``, ``stays_open=``),
lex/lex_app/reflex/ui/handlers.py (the dialog's name in a run, a kept-open job's refusal and end),
lex/lex_app/reflex/ui/forms.py (``receive``, ``done``), lex/lex_app/reflex/ui/state.py (``ui_dialog_submit``,
``dialog_name``, the dialog's opening), lex/lex_app/reflex/ui/context.py (``RESERVED``, ``Invocation.dialog``),
lex/lex_app/reflex/ui/pages/table_parts.py (``switch_filter(visible_when=, hidden=)``),
lex/lex_app/reflex/ui/pages/rows_table.py (``_view``, ``set_switch``, the hidden count),
lex/lex_app/reflex/ui/pages/tables.py (the empty state's line), docs_site/content/let-people-act/dialogs.md,
docs_site/content/show-your-data/tables.md.
Run: python -m lex pytest lex/test_project/tests/init/test_1jb_ui_batch_r.py -v
"""

from __future__ import annotations

import asyncio
import re
import threading
import time
from pathlib import Path

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import context, results, testing
from lex.lex_app.reflex.ui.pages import rows_table
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State

pytestmark = pytest.mark.init

SEEN: list = []
GATE = threading.Event()
ROOT = Path(__file__).resolve().parents[4]


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _toasts(h) -> list:
    return [one.message for one in h.results if isinstance(one, results.Toast)]


def _page(route: str, *parts):
    return ui.record(title="Plan", sections=[ui.section("Plan", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _idents(text: str) -> list:
    found = re.findall(r'ui_dialog", \(\{ \["dialog"\] : "([^"]+)"', text)
    assert found, "a button opens the dialog through State.ui_dialog"
    return list(dict.fromkeys(found))


def _session(steps, route, token):
    async def scenario():
        async with testing.Harness(user="anna", token=token) as h:
            await h.open_tab(route)
            await (await h.send(State, "ui_open", page=route)).wait_all()
            return await steps(h)

    return asyncio.run(scenario())


async def _until(h, test, seconds: float = 5.0) -> None:
    deadline = time.monotonic() + seconds
    while not test(await h._state(State)) and time.monotonic() < deadline:
        await asyncio.sleep(0.02)


class JbPlan(ui.State):
    """A plan's days, each changed in a dialog of the same shape; and an office moved by a slow check."""

    @ui.action
    def may_edit(self, key: str):
        SEEN.append(("check", key, self.dialog_name))

    @ui.action
    def set_day(self, key: str, values):
        SEEN.append(("set", key, self.dialog_name, values["day"]))

    @ui.job
    def note_day(self, key: str, values):
        SEEN.append(("noted", key, self.dialog_name))

    @ui.action
    def plain(self):
        SEEN.append(("plain", self.dialog_name))

    @ui.action
    def may_move(self, key: str):
        pass

    @ui.job
    def move(self, key: str, values):
        GATE.wait(5)
        SEEN.append(("tried", key, values["city"]))
        if values["city"] != "Lyon":
            raise ui.Refuse("That street is not in that city.", fields={"city": "Not found for that street."})
        SEEN.append(("moved", key))

    @ui.action
    def move_now(self, key: str, values):
        pass


DEADLINE = ui.dialog("Change the deadline", fields=[ui.field("day")], submit=JbPlan.set_day, check=JbPlan.may_edit,
                     name="deadline", enter_submits=False)
START = ui.dialog("Change the start", fields=[ui.field("day")], submit=JbPlan.set_day, check=JbPlan.may_edit,
                  name="start")
NOTE = ui.dialog("Note the day", fields=[ui.field("day")], submit=JbPlan.note_day, check=JbPlan.may_edit,
                 name="review")
ADDRESS = ui.dialog("Change the address", fields=[ui.field("street"), ui.field("city")], submit=JbPlan.move,
                    check=JbPlan.may_move, stays_open=True)


class TestCluster01jb_DialogEnterAndNames(SimpleTestCase):
    """1.2157-1.2158: Enter kept from sending a dialog; one handler for several dialogs, told which by the server."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2157_enter_in_a_dialog_field_does_not_send_it(self) -> None:
        """
        Scenario 1.2157: ui.dialog(enter_submits=False)
        Given: a dialog declared with enter_submits=False, and one without
        When:  both are built on a page; enter_submits= is declared as a word
        Then:  the first dialog's form keeps Enter in a one-line input from sending it (lex.ui's key handler, marked
               data-lex-enter="off"); the other dialog's form does not; a non-bool is a TypeError
        """
        text = _text(_page("/t1jb/enter", ui.button("Deadline", "p-1", opens=DEADLINE)))
        self.assertIn('"data-lex-enter":"off"', text)
        self.assertIn("event.key === 'Enter'", text)
        plain = _text(_page("/t1jb/enter2", ui.button("Start", "p-1", opens=START)))
        self.assertNotIn('"data-lex-enter":"off"', plain)
        with self.assertRaises(TypeError):
            ui.dialog("Change the day", fields=[ui.field("day")], submit=JbPlan.set_day, check=JbPlan.may_edit,
                      enter_submits="no")

    def test_1_2158_one_handler_learns_its_dialog_from_the_server(self) -> None:
        """
        Scenario 1.2158: ui.dialog(name=) and self.dialog_name
        Given: two dialogs of one shape sharing their check and submit, named "deadline" and "start", and a job
               dialog named "review"
        When:  each opens and is sent; the job's body reads the name after its dialog closed; the shared handler runs
               from a page button; name= is declared wrongly
        Then:  the check and the submit read "deadline" in the first dialog and "start" in the second; the job reads
               "review"; a run that is no dialog's reads ""; dialog_name is a reserved name; a wrong name= is a
               TypeError
        """
        text = _text(_page("/t1jb/names", ui.button("Deadline", "p-1", opens=DEADLINE),
                           ui.button("Start", "p-1", opens=START), ui.button("Note", "p-1", opens=NOTE),
                           ui.button("Plain", JbPlan.plain)))
        deadline, start, note = _idents(text)

        async def steps(h):
            for ident, day in ((deadline, "2027-01-04"), (start, "2026-12-20")):
                await (await h.send(State, "ui_dialog", dialog=ident, args=["p-1"])).wait_all()
                await (await h.send(State, "ui_dialog_submit", dialog=ident, values={"day": day})).wait_all()
            await (await h.send(State, "ui_dialog", dialog=note, args=["p-1"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=note, values={"day": "x"})).wait_all()
            deadline_at = time.monotonic() + 5
            while ("noted", "p-1", "review") not in SEEN and time.monotonic() < deadline_at:
                await asyncio.sleep(0.02)
            await (await h.send(JbPlan, "plain")).wait_all()

        _session(steps, "/t1jb/names", "tab-jb-names")
        self.assertIn(("check", "p-1", "deadline"), SEEN)
        self.assertIn(("set", "p-1", "deadline", "2027-01-04"), SEEN)
        self.assertIn(("check", "p-1", "start"), SEEN)
        self.assertIn(("set", "p-1", "start", "2026-12-20"), SEEN)
        self.assertIn(("noted", "p-1", "review"), SEEN)
        self.assertIn(("plain", ""), SEEN)
        self.assertIn("dialog_name", context.RESERVED)
        for wrong in ("", "two\nlines", "x" * 101, 7):
            with self.assertRaises(TypeError):
                ui.dialog("Change the day", fields=[ui.field("day")], submit=JbPlan.set_day, check=JbPlan.may_edit,
                          name=wrong)


class TestCluster01jb_DialogStaysOpen(SimpleTestCase):
    """1.2159-1.2160: a job's dialog that stays open while the job runs: its refusal in place, closed when done."""

    def setUp(self) -> None:
        SEEN.clear()
        GATE.set()

    def test_1_2159_a_jobs_refusal_stands_in_the_open_dialog(self) -> None:
        """
        Scenario 1.2159: ui.dialog(stays_open=True) with an @ui.job submit
        Given: an address dialog whose job checks the address off the tab's lock
        When:  it is built; it opens and is sent with a wrong city; then sent again with the right one
        Then:  the dialog shows the job's bar; after the first send it is still open, its refusal in place in the
               job's words and at the city field, no toast; after the second the office moved and the dialog closed
        """
        text = _text(_page("/t1jb/address", ui.button("Change address", "o-3", opens=ADDRESS)))
        ident = _idents(text)[0]
        self.assertIn("JbPlan.move", text)

        async def steps(h):
            await (await h.send(State, "ui_dialog", dialog=ident, args=["o-3"])).wait_all()
            await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                values={"street": "Rue Neuve", "city": "Paris"})).wait_all()
            await _until(h, lambda s: dict(s.ui_refused).get("JbPlan.move"))
            held = await h._state(State)
            first = (held.ui_asking, dict(held.ui_refused).get("JbPlan.move", {}), dict(held.ui_invalid),
                     list(_toasts(h)))
            await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                values={"street": "Rue Neuve", "city": "Lyon"})).wait_all()
            await _until(h, lambda s: not s.ui_asking)
            held = await h._state(State)
            return first, held.ui_asking

        first, after = _session(steps, "/t1jb/address", "tab-jb-address")
        asking, refused, invalid, toasts = first
        self.assertEqual(asking, ident, "the refused dialog stays open")
        self.assertEqual(refused.get("message"), "That street is not in that city.")
        self.assertEqual(invalid.get("JbPlan.move|city"), "Not found for that street.")
        self.assertNotIn("That street is not in that city.", toasts)
        self.assertIn(("moved", "o-3"), SEEN)
        self.assertEqual(after, "", "done, the dialog closed")

    def test_1_2160_only_the_opening_that_sent_it_and_one_send_at_a_time(self) -> None:
        """
        Scenario 1.2160: a kept-open job's end reaches only its own opening
        Given: the address dialog, its job held at a gate
        When:  (a) it is sent, sent again while the job runs, then dismissed; the job refuses; (b) it is sent, closed and
               opened again; the job succeeds; stays_open= is declared on an action's dialog, or with once=True
        Then:  (a) the job ran once; its refusal is a toast, and nothing is open; (b) the new opening stays open; the
               wrong declarations are TypeErrors
        """
        ident = _idents(_text(_page("/t1jb/address2", ui.button("Change address", "o-4", opens=ADDRESS))))[0]

        async def steps(h):
            GATE.clear()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["o-4"])).wait_all()
            await h.send(State, "ui_dialog_submit", dialog=ident, values={"street": "Rue Neuve", "city": "Paris"})
            await _until(h, lambda s: dict(s.ui_running).get("JbPlan.move"))
            await (await h.send(State, "ui_dialog_submit", dialog=ident,
                                values={"street": "Rue Neuve", "city": "Nice"})).wait_all()
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            GATE.set()
            await _until(h, lambda s: not dict(s.ui_running).get("JbPlan.move"))
            await asyncio.sleep(0.2)
            held = await h._state(State)
            dismissed = (held.ui_asking, dict(held.ui_refused).get("JbPlan.move"), list(_toasts(h)))
            GATE.clear()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["o-4"])).wait_all()
            await h.send(State, "ui_dialog_submit", dialog=ident, values={"street": "Rue Neuve", "city": "Lyon"})
            await _until(h, lambda s: dict(s.ui_running).get("JbPlan.move"))
            await (await h.send(State, "ui_ask_close", open=False)).wait_all()
            await (await h.send(State, "ui_dialog", dialog=ident, args=["o-4"])).wait_all()
            GATE.set()
            await _until(h, lambda s: ("moved", "o-4") in SEEN and not dict(s.ui_running).get("JbPlan.move"))
            await asyncio.sleep(0.2)
            return dismissed, (await h._state(State)).ui_asking

        try:
            dismissed, reopened = _session(steps, "/t1jb/address2", "tab-jb-opening")
        finally:
            GATE.set()
        asking, refused, toasts = dismissed
        self.assertEqual([one for one in SEEN if one[0] == "tried"][:1], [("tried", "o-4", "Paris")], (SEEN, dismissed))
        self.assertEqual(len([one for one in SEEN if one[0] == "tried"]), 2, f"one run per send that started: {SEEN}")
        self.assertEqual(asking, "")
        self.assertFalse(refused, "no dialog to stand in: not kept as the form's refusal")
        self.assertIn("That street is not in that city.", toasts)
        self.assertEqual(reopened, ident, "the job's end never closes another opening")
        with self.assertRaises(TypeError):
            ui.dialog("Move now", fields=[ui.field("city")], submit=JbPlan.move_now, check=JbPlan.may_move,
                      stays_open=True)
        with self.assertRaises(TypeError):
            ui.dialog("Move once", fields=[ui.field("city")], submit=JbPlan.move, check=JbPlan.may_move,
                      stays_open=True, once=True)


class JbRequests(ui.State):
    """Requests in two queues; closed ones on request, in the open queue only."""

    @ui.rows
    def rows(self, view):
        SEEN.append(dict(view))
        rows = [{"id": 1, "title": "Printer", "queue": "mine", "closed": False},
                {"id": 2, "title": "Badge", "queue": "open", "closed": True},
                {"id": 3, "title": "Lamp", "queue": "open", "closed": True},
                {"id": 4, "title": "Chair", "queue": "open", "closed": True}]
        rows = [row for row in rows if row["queue"] == view["queue"]]
        return [row for row in rows if view["closed"] or not row["closed"]]


def _requests(**switch):
    return ui.table(JbRequests.rows, columns=["title"], empty="No open requests", filters=[
        ui.chips("queue", {"open": "Open", "mine": "Mine"}),
        ui.switch_filter("closed", "Show closed", **switch)])


class TestCluster01jb_SwitchForOneChip(SimpleTestCase):
    """1.2161-1.2162: a switch for one chip; the rows an empty table's switch hides, counted by the server."""

    def setUp(self) -> None:
        SEEN.clear()

    def test_1_2161_a_switch_belongs_to_one_chip(self) -> None:
        """
        Scenario 1.2161: ui.switch_filter(visible_when=("queue", "open"))
        Given: a table of requests with a queue's chips and "Show closed" for the open queue only
        When:  it is built; "Show closed" is turned on in the open queue; "Mine" is chosen; the switch is sent while
               "Mine" is chosen; "Open" is chosen again; visible_when= names chips the table lacks, or a value they
               do not offer
        Then:  the switch is drawn only while the chips hold "open"; the handler reads closed True in the open queue,
               False in "Mine" whatever was sent; the wrong declarations are refused
        """
        table = _requests(visible_when=("queue", "open"))
        text = _text(table.build(Build(page="t", route="/t1jb/requests", caption="Requests")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertIn("view_chips", text)
        self.assertIn('"open"', text)

        async def scenario():
            async with testing.Harness(user="anna", token="tab-jb-switch") as h:
                await h.open_tab("/t1jb/requests")
                await (await h.send(state, "open"))
                await (await h.send(state, "set_switch", name="closed", on=True))
                await (await h.send(state, "set_chip", name="queue", value="mine"))
                await (await h.send(state, "set_switch", name="closed", on=True))
                await (await h.send(state, "set_chip", name="queue", value="open"))

        asyncio.run(scenario())
        views = [one for one in SEEN if isinstance(one, dict)]
        self.assertIn({"queue": "open", "closed": True}, views)
        self.assertIn({"queue": "mine", "closed": False}, views)
        self.assertNotIn({"queue": "mine", "closed": True}, views)
        for wrong in (("lane", "open"), ("queue", "closed"), "queue", ("queue",)):
            with self.subTest(wrong=wrong), self.assertRaises((TypeError, ValueError)):
                _requests(visible_when=wrong)

    def test_1_2162_an_empty_table_says_what_its_switch_hides(self) -> None:
        """
        Scenario 1.2162: ui.switch_filter(hidden="{count} closed hidden")
        Given: the requests table whose open queue holds only closed requests
        When:  it is built and opens (the switch off); "Show closed" is turned on; hidden= is declared without
               {count}, on a table without empty=, or on two switches
        Then:  the empty state says the table's empty= and the words with the server's count (view_hidden 3, the
               handler asked once more with the switch on); with the switch on the rows show and nothing is hidden;
               the wrong declarations are refused
        """
        table = _requests(hidden="{count} closed hidden")
        text = _text(table.build(Build(page="t", route="/t1jb/requests2", caption="Requests")))
        state = rows_table._CACHE_BY_TABLE[table]
        self.assertIn("{count} closed hidden", text)
        self.assertIn("view_hidden", text)

        async def scenario():
            async with testing.Harness(user="anna", token="tab-jb-hidden") as h:
                await h.open_tab("/t1jb/requests2")
                await (await h.send(state, "open"))
                empty = (await h._state(state)).view_hidden
                await (await h.send(state, "set_switch", name="closed", on=True))
                held = await h._state(state)
                return empty, held.view_hidden, [row["title"] for row in held.page_rows]

        empty, shown, titles = asyncio.run(scenario())
        self.assertEqual(empty, 3)
        self.assertIn({"queue": "open", "closed": True}, SEEN, "asked once more with the switch on")
        self.assertEqual(shown, 0)
        self.assertEqual(sorted(titles), ["Badge", "Chair", "Lamp"])
        with self.assertRaises((TypeError, ValueError)):
            ui.switch_filter("closed", "Show closed", hidden="closed hidden")
        with self.assertRaises((TypeError, ValueError)):
            ui.table(JbRequests.rows, columns=["title"], filters=[
                ui.chips("queue", {"open": "Open", "mine": "Mine"}),
                ui.switch_filter("closed", "Show closed", hidden="{count} closed hidden")])
        with self.assertRaises((TypeError, ValueError)):
            ui.table(JbRequests.rows, columns=["title"], empty="None", filters=[
                ui.chips("queue", {"open": "Open", "mine": "Mine"}),
                ui.switch_filter("closed", "Show closed", hidden="{count} closed hidden"),
                ui.switch_filter("old", "Show old", hidden="{count} old hidden")])


class TestCluster01jb_Docs(SimpleTestCase):
    """1.2163: the docs say what batch R adds."""

    def test_1_2163_the_docs_name_batch_rs_arguments(self) -> None:
        """
        Scenario 1.2163: dialogs.md, tables.md, what-code-knows.md and lex.ui's docstring
        Given: the docs
        When:  they are read
        Then:  dialogs.md names enter_submits=, name=, self.dialog_name and stays_open=; tables.md names
               visible_when= and hidden= on a switch; what-code-knows.md lists self.dialog_name; lex.ui names them
        """
        content = ROOT / "docs_site" / "content"
        dialogs = (content / "let-people-act" / "dialogs.md").read_text()
        for words in ("enter_submits=False", "name=", "self.dialog_name", "stays_open=True"):
            self.assertIn(words, dialogs)
        tables = (content / "show-your-data" / "tables.md").read_text()
        for words in ("visible_when=(", "hidden=\"{count}"):
            self.assertIn(words, tables)
        self.assertIn("self.dialog_name", (content / "let-people-act" / "what-code-knows.md").read_text())
        lex_ui = (ROOT / "lex" / "ui.py").read_text()
        for words in ("stays_open=True", "self.dialog_name", "visible_when=", "hidden="):
            self.assertIn(words, lex_ui)
