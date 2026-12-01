"""lex.ui final review, fix batch B3: the server's checks decide by what happened, never by words or a guess.

Intent: a refusal is a refusal whatever words it has -- a dialog's check that refuses with an empty sentence keeps the
dialog closed and its submit from running, an action, a job, a load or a file drop refused without words says lex-app's
standard sentence (never a crash, never "nothing happened"); a title alone is the sentence. A step's `locked=` and
`done=`, and a field's `options=` taken from the state, are read on the server exactly as the browser shows them: only
a field or a computed var of the right type is accepted, anything else (an `rx.cond`, a comparison, an item of a dict)
is refused when the page is built. A page title written as an expression is not guessed for `ui.frame(opened=)`.
`ui.confirm(acknowledge=)` is accepted only where the server enforces it, on a `@ui.action` or `@ui.job`. A
regression opens a refused dialog, runs its submit, crashes on an empty refusal, lets a step locked in the browser
open by its address (or its handler run sent straight), shows a dict as a toast, accepts a value the browser never
offered, or accepts ticks nobody counts.
Cluster 1hm -- scenarios 1.1453-1.1461. Type: I.
Covers: lex/lex_app/reflex/ui/handlers.py (Outcome, _classify, _toast, action, job, load, run_check), lex/lex_app/
reflex/ui/runs.py (mark_finished), lex/lex_app/reflex/ui/state.py (ui_dialog, ui_dialog_submit), lex/lex_app/
reflex/ui/uploads.py (_refusal), lex/lex_app/reflex/ui/queues.py (_one), lex/lex_app/reflex/ui/pages/parts.py
(state_field), lex/lex_app/reflex/ui/pages/steps.py (_source, Steps), lex/lex_app/reflex/ui/pages/forms.py
(choices, _acknowledged), lex/lex_app/reflex/ui/pages/frame.py (_title_of), lex/lex_app/reflex/ui/pages/vocab.py
(button).
Run: python -m lex pytest lex/test_project/tests/init/test_1hm_ui_server_checks.py -v
"""

from __future__ import annotations

import asyncio
import os
import pathlib
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

import pytest
import reflex as rx
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex import dashboards, shell
from lex.lex_app.reflex.ui import forms as rules
from lex.lex_app.reflex.ui import handlers, leave, private, review, runs, table_actions, testing, workspace
from lex.lex_app.reflex.ui.pages import declare, dialogs, frame, links, steps
from lex.lex_app.reflex.ui.pages import forms as page_forms
from lex.lex_app.reflex.ui.pages.parts import PageError
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

DONE: list = []
STANDARD = "This cannot be done."
STALE = "This dialog is no longer current. Open it again."
CLOSED = "The ledger is closed"
PDF = b"%PDF-1.7\n" + b"x" * 2_000

#: Every registry a page's build fills, emptied for each test and put back after it.
REGISTRIES = (declare._DECLARED, handlers._PAGES, leave._PAGES, leave._RAW, review._GUARDED, review._PLAIN,
              steps._GATED, steps._PLACED, steps._STEPS, table_actions._HELD, table_actions._PLAIN,
              table_actions._TABLES, dialogs._OPENED, dialogs._BUILT_ON, page_forms._ACKNOWLEDGED,
              page_forms._ACKNOWLEDGED_ON, links._REFLEX_PAGES, shell._PLACES, rules._RECEIVES)


class LedgerDesk(ui.State):
    """Two dialogs whose checks refuse without a sentence: one with a title, one with nothing at all."""

    reason: str = ""            # why the ledger is closed: "" -- a record may carry none
    closed: bool = True

    @ui.action
    def may_edit(self, key: int):
        if self.closed:
            raise ui.Refuse(self.reason, title=CLOSED)

    @ui.action
    def may_change(self, key: int):
        if self.closed:
            raise ui.Refuse(self.reason)

    @ui.action
    def set_amount(self, key: int, values):
        DONE.append(("amount", key, values["amount"]))

    @ui.action
    def set_rate(self, key: int, values):
        DONE.append(("rate", key, values["rate"]))


AMOUNT = ui.dialog("Change the amount", fields=[ui.field("amount", kind="number", required=True)],
                   submit=LedgerDesk.set_amount, check=LedgerDesk.may_edit)
RATE = ui.dialog("Change the rate", fields=[ui.field("rate", kind="number", required=True)],
                 submit=LedgerDesk.set_rate, check=LedgerDesk.may_change)


def ledger_home():
    """The project's main(): two buttons opening the dialogs for entry 7."""
    return ui.record(title="Ledger", sections=[ui.section("Entry", ui.button("Change the amount", 7, opens=AMOUNT),
                                                          ui.button("Change the rate", 7, opens=RATE))])


class Wordless(ui.State):
    """Handlers that refuse without words."""

    loaded: bool = False

    @ui.action
    def hold(self):
        raise ui.Refuse("")

    @ui.job
    def export(self):
        raise ui.Refuse("", title="Nothing to export")

    @ui.load
    def read(self):
        raise ui.Refuse("")


@ui.rule
def t1hm_wordless(user, params):
    raise ui.Refuse("")


class DropDesk(ui.State):
    """A form with a file field whose handler's rule refuses without words."""

    @ui.action(requires=t1hm_wordless)
    def send(self, values):
        DONE.append(("send", values["scan"].name))


class GateDesk(ui.State):
    """A page's steps, locked by values of several shapes."""

    rows: int = 0
    reason: str = ""
    flag: bool = False
    reasons: dict[str, str] = {"send": "", "audit": "Internal: audit 4711 pending"}

    @rx.var
    def why_send_waits(self) -> str:
        return "" if self.rows else "Add a row first."

    @rx.var
    def added(self) -> bool:
        return self.rows > 0

    @ui.action
    def add(self):
        self.rows += 1

    @ui.action
    def send(self):
        DONE.append(("send", self.rows))


class AckDesk(ui.State):
    """Handlers a confirmation with boxes to tick could be put on."""

    @ui.custom
    def wipe(self):
        DONE.append("wipe")

    @rx.event
    def raw_wipe(self):
        DONE.append("raw wipe")

    @ui.action
    def purge(self, key: int):
        DONE.append(("purge", key))

    @ui.job
    def flush(self, key: int):
        DONE.append(("flush", key))


class RegionDesk(ui.State):
    """Options a form's choice takes from the state."""

    regions: list[str] = ["north", "south"]
    area: str = "east"
    by_area: dict[str, list[str]] = {"east": ["east-1"], "west": ["west-1"]}

    @rx.var
    def open_regions(self) -> list[str]:
        return [one for one in self.regions if one != "south"]

    @ui.action
    def pick(self, values):
        DONE.append(("pick", values["region"]))


class SortDesk(ui.State):
    """A queue whose function refuses rows without words."""

    @ui.rows
    def files(self):
        return [{"id": "a.pdf", "name": "a.pdf"}, {"id": "b.txt", "name": "b.txt"}, {"id": "c.doc", "name": "c.doc"}]

    @ui.queue(rows="files")
    def sort_one(self, row):
        if row["id"] == "b.txt":
            raise ui.Refuse("")
        if row["id"] == "c.doc":
            return ui.Refuse("", title="Skipped")
        return "sorted"


SORT_TABLE = ui.queue_table(SortDesk.sort_one, columns=["name"], start="Sort all")


class TitleDesk(ui.State):
    """A page whose title is a value of the state."""

    name: str = ""
    code: str = ""

    @rx.var
    def heading(self) -> str:
        return f"Order {self.name}" if self.name else "New order"

    @ui.load
    def open(self):
        self.name, self.code = "Seven", "SECRET-7"


TITLED: list = []


def remember(user, page):
    TITLED.append((page.route, page.title))


def _toasts(h) -> list:
    return [(one.message, one.tone) for one in h.results if hasattr(one, "tone")]


class _Backend(SimpleTestCase):
    """A production backend: the compile (another process) built the pages; this process only starts the app."""

    def setUp(self):
        review.clear()
        workspace.clear()
        private.clear()
        DONE.clear()
        for registry in REGISTRIES:
            target = patch.dict(registry, clear=True)
            target.start()
            self.addCleanup(target.stop)
        for target in (patch.object(shell, "_NAV", []), patch.object(frame, "_FRAME", None),
                       patch.object(leave, "_UNKNOWN", set()), patch.object(leave, "_UNKNOWN_USES", set()),
                       patch.object(leave, "_PARTS", set(), create=True),
                       patch.object(leave, "_SEEN", set(), create=True),
                       patch.object(dashboards, "_FIRST", {}, create=True),
                       patch.object(declare, "_APP", None, create=True),
                       patch.object(rx, "page", lambda **kwargs: (lambda fn: fn)),
                       patch.object(dashboards, "load_structure", lambda *a, **k: None),
                       patch.object(dashboards, "dashboard_models", lambda *a, **k: {})):
            target.start()
            self.addCleanup(target.stop)
        # A dialog's guard is registered where it is declared (module level, every process): put it back.
        review.guard(LedgerDesk.set_amount, "dialog", LedgerDesk.may_edit)
        review.guard(LedgerDesk.set_rate, "dialog", LedgerDesk.may_change)

    def _compiled(self, build, *wanted):
        """The ids the browser holds for the dialogs ``wanted``: what the compile built -- then this process forgets
        it all, as a production backend that never compiled the page starts with nothing."""
        snapshot = [dict(registry) for registry in REGISTRIES]
        build()
        ids = [next(ident for ident, one in dialogs._OPENED.items() if one is dialog) for dialog in wanted]
        for registry, before in zip(REGISTRIES, snapshot):
            registry.clear()
            registry.update(before)
        return ids

    def _start(self, structure=None):
        """The app starts: create_app's lex.ui step, no compile, `/` never evaluated."""
        app = SimpleNamespace(add_page=lambda page, **kwargs: None, register_lifespan_task=lambda task: None)
        with patch.object(dashboards, "load_structure", lambda *a, **k: structure), \
                patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(app)
        return app

    @staticmethod
    def _session(steps_of, route="/", user="anna"):
        async def scenario():
            async with testing.Harness(user=user) as h:
                await h.open_tab(route)
                await (await h.send(State, "ui_open", page=route))
                result = await steps_of(h)
                await asyncio.sleep(0.05)
                return h, result

        return asyncio.run(scenario())


class TestCluster01hm_ServerChecks(_Backend):
    """Cluster 1hm: refusals by what happened; expressions the server would misread refused at build."""

    # -- 1.1453 -----------------------------------------------------------------------------------------------------
    def test_01_1453_a_check_refusing_without_words_keeps_the_dialog_closed_and_its_submit_unrun(self):
        """
        Scenario 1.1453: a dialog's check that refuses with an empty sentence, in a production backend
        Given: main()'s Amount dialog, whose check raises ui.Refuse(reason, title="The ledger is closed") with an empty
               reason, and its Rate dialog, whose check raises ui.Refuse(reason) with nothing at all; the compile built
               main(), this backend never evaluates `/`
        When: the app starts; with the ledger closed, Amount and Rate are pressed and their submits are sent straight;
              then the ledger opens, Amount is pressed, the ledger closes again and the dialog is sent; then the
              ledger opens and Amount is pressed and sent once more
        Then: neither dialog opens -- Amount's refusal is told by its title, Rate's by lex-app's standard sentence,
              and nothing fails; the submits sent straight and the one sent after the check refused again run
              nothing (that dialog closes); the last one runs once
        """
        amount, rate = self._compiled(ui.dashboard(ledger_home), AMOUNT, RATE)
        self._start(structure=SimpleNamespace(main=ui.dashboard(ledger_home), __name__="t1hm_structure"))

        async def open_(h, dialog):
            await (await h.send(State, "ui_dialog", dialog=dialog, args=[7])).wait_all()
            return (await h._state(State)).ui_asking

        async def submit(h, dialog, values):
            await (await h.send(State, "ui_dialog_submit", dialog=dialog, values=values)).wait_all()
            await asyncio.sleep(0.05)

        async def steps_of(h):
            seen = {"amount": await open_(h, amount), "rate": await open_(h, rate)}
            await submit(h, amount, {"amount": "5"})
            await submit(h, rate, {"rate": "2"})
            await (await h.send(LedgerDesk, "set_amount", key=7, values={"amount": "6"})).wait_all()
            closed_toasts = _toasts(h)
            await h.set_fields(LedgerDesk, closed=False)
            seen["opened"] = await open_(h, amount)
            await h.set_fields(LedgerDesk, closed=True)
            await submit(h, amount, {"amount": "8"})
            seen["after"] = (await h._state(State)).ui_asking
            ran_while_closed = list(DONE)
            await h.set_fields(LedgerDesk, closed=False)
            await open_(h, amount)
            await submit(h, amount, {"amount": "9"})
            return seen, closed_toasts, ran_while_closed

        h, (seen, closed_toasts, ran_while_closed) = self._session(steps_of)
        self.assertEqual((seen["amount"], seen["rate"]), ("", ""), "a check that refused keeps its dialog closed")
        self.assertIn((CLOSED, "warning"), closed_toasts, "the title alone is the refusal's sentence")
        self.assertIn((STANDARD, "warning"), closed_toasts, "no words at all: lex-app's standard sentence")
        self.assertIn(STALE, [o.message for o in h.outcomes], "a submit sent straight is refused")
        self.assertEqual(seen["opened"], amount, "an open ledger opens the dialog")
        self.assertEqual(seen["after"], "", "the check refused again when the dialog was sent: it closes")
        self.assertEqual(ran_while_closed, [], "no submit ran while the check refused")
        self.assertEqual(DONE, [("amount", 7, 9)], "the dialog sent while the check passes runs once")
        self.assertNotIn("error", [o.kind for o in h.outcomes], "an empty refusal is no failure")

    # -- 1.1454 -----------------------------------------------------------------------------------------------------
    def test_02_1454_an_empty_refusal_says_the_standard_sentence_in_every_handler(self):
        """
        Scenario 1.1454: ui.Refuse("") in an action, a job and a load
        Given: an action raising ui.Refuse(""), a job raising ui.Refuse("", title="Nothing to export"), a load
               raising ui.Refuse("")
        When: each runs as pressed (ui.testing.run)
        Then: none fails; the action is refused with lex-app's standard sentence, as a warning toast; the job with its
              title, once; the load's failure is kept for its section with the standard sentence; each refusal is
              what the view shows as the handler's last failure
        """
        action = testing.run(Wordless, "hold")
        self.assertEqual(action.refused, STANDARD)
        self.assertEqual([(t.message, t.tone) for t in action.toasts], [(STANDARD, "warning")])
        self.assertEqual(action.failed.get(runs.key_of(Wordless.hold)), STANDARD)

        job = testing.run(Wordless, "export")
        self.assertEqual(job.refused, "Nothing to export")
        self.assertEqual([(t.message, t.tone, t.description or "") for t in job.toasts],
                         [("Nothing to export", "warning", "")], "the title is said once, not twice")
        self.assertEqual(job.failed.get(runs.key_of(Wordless.export)), "Nothing to export")

        load = testing.run(Wordless, "read")
        self.assertEqual(load.refused, STANDARD)
        self.assertEqual(load.failed.get(runs.key_of(Wordless.read)), STANDARD, "the section shows why")

    # -- 1.1455 -----------------------------------------------------------------------------------------------------
    def test_03_1455_a_drop_refused_without_words_is_refused(self):
        """
        Scenario 1.1455: a file dropped on a form whose handler's rule refuses with ui.Refuse("")
        Given: a page holding a form with a file field; its handler requires a rule that raises ui.Refuse("")
        When: the app starts and anna drops a file on the field
        Then: the drop is refused at the field with lex-app's standard sentence; nothing is staged
        """
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        target = patch.dict(os.environ, {"LEX_UI_WORKSPACE_DIR": str(pathlib.Path(folder.name) / "ws")})
        target.start()
        self.addCleanup(target.stop)

        @ui.page("/t1hm/drop")
        def drop():
            return ui.form(title="Send a scan", submit=DropDesk.send,
                           fields=[ui.field("scan", kind="file", accept=[".pdf"], required=True)])

        self._start()

        async def steps_of(h):
            await h.upload(DropDesk.send, "scan", {"a.pdf": PDF})
            state = await h._state(State)
            return dict(state.ui_uploads), dict(state.ui_invalid).get(f"{runs.key_of(DropDesk.send)}|scan")

        _h, (staged, said) = self._session(steps_of, route="/t1hm/drop")
        self.assertEqual(staged, {}, "nothing is staged for a refused drop")
        self.assertEqual(said, STANDARD)

    # -- 1.1456 -----------------------------------------------------------------------------------------------------
    def test_04_1456_a_steps_lock_or_mark_the_server_cannot_read_is_refused_at_the_start(self):
        """
        Scenario 1.1456: ui.step(locked=/done=) written as an expression, or as a value of the wrong type
        Given: pages whose step is locked by rx.cond(rows > 0, "", "Add a row first."), by an item of a dict, by a
               yes/no field, or marked done by a comparison, by rx.cond, or by a text field
        When: the app starts with each page
        Then: each stops the start, saying the value must be a field or a computed var (of text for locked=, of
              yes/no for done=); the same page with a computed var starts
        """
        shapes = {
            "locked cond": dict(locked=rx.cond(GateDesk.rows > 0, "", "Add a row first.")),
            "locked dict item": dict(locked=GateDesk.reasons["send"]),
            "locked bool field": dict(locked=GateDesk.flag),
            "done comparison": dict(done=GateDesk.rows > 0),
            "done cond": dict(done=rx.cond(GateDesk.rows > 0, True, False)),
            "done text field": dict(done=GateDesk.reason),
        }
        for name, given in shapes.items():
            with self.subTest(shape=name):
                declare._DECLARED.clear()
                route = "/t1hm/" + name.replace(" ", "-")

                @ui.page(route)
                def gate():
                    return ui.record(title="Gate", sections=[ui.section("Gate", ui.steps([
                        ui.step("Add rows", body=[ui.button("Add", GateDesk.add)]),
                        ui.step("Send", body=[ui.text("Send it.")], **given)]))])

                with self.assertRaises(PageError) as wrong:
                    self._start()
                self.assertIn("computed var", str(wrong.exception))
                self.assertIn("text" if "locked" in name else "yes/no", str(wrong.exception))
        declare._DECLARED.clear()

        @ui.page("/t1hm/gate-ok")
        def gate_ok():
            return ui.record(title="Gate", sections=[ui.section("Gate", ui.steps([
                ui.step("Add rows", body=[ui.button("Add", GateDesk.add)], done=GateDesk.added),
                ui.step("Send", body=[ui.text("Send it.")], locked=GateDesk.why_send_waits)]))])

        self._start()
        self.assertIsNotNone(steps.of("/t1hm/gate-ok"), "a computed var lock starts")

    # -- 1.1457 -----------------------------------------------------------------------------------------------------
    def test_05_1457_a_computed_var_lock_is_read_on_the_server_as_the_browser_shows_it(self):
        """
        Scenario 1.1457: a step locked by a computed var, in a production backend
        Given: a page whose Send step is locked by a computed var ("Add a row first." while there are no rows) and
               holds Send; the app starts (no compile)
        When: with no rows, the address asks for ?step=send and Send is sent straight; then a row is added, the
              address asks for ?step=send and Send is sent straight
        Then: first the step stays shut with its reason as a warning and Send runs nothing; then the step opens and
              Send runs once
        """
        @ui.page("/t1hm/plan")
        def plan():
            return ui.record(title="Plan", sections=[ui.section("Plan", ui.steps([
                ui.step("Add rows", body=[ui.button("Add", GateDesk.add)]),
                ui.step("Send", body=[ui.button("Send", GateDesk.send)], locked=GateDesk.why_send_waits)]))])

        self._start()

        async def ask_for(h, url):
            await h.navigate(url)
            await (await h.send(State, "ui_open", page="/t1hm/plan"))
            await asyncio.sleep(0.05)
            return dict((await h._state(State)).ui_steps).get("/t1hm/plan")

        async def steps_of(h):
            shut = await ask_for(h, "/t1hm/plan?step=send")
            await (await h.send(GateDesk, "send")).wait_all()
            ran_shut = list(DONE)
            await (await h.send(GateDesk, "add")).wait_all()
            opened = await ask_for(h, "/t1hm/plan?step=send")
            await (await h.send(GateDesk, "send")).wait_all()
            return shut, ran_shut, opened

        h, (shut, ran_shut, opened) = self._session(steps_of, route="/t1hm/plan")
        self.assertEqual(shut, "add-rows", "a locked step does not open by its address")
        self.assertIn(("Add a row first.", "warning"), _toasts(h))
        self.assertEqual(ran_shut, [], "a locked step's handler sent straight runs nothing")
        self.assertEqual(opened, "send")
        self.assertEqual(DONE, [("send", 1)])

    # -- 1.1458 -----------------------------------------------------------------------------------------------------
    def test_06_1458_ticks_are_accepted_only_where_the_server_counts_them(self):
        """
        Scenario 1.1458: ui.confirm(acknowledge=) on handlers the server cannot guard
        Given: a @ui.custom handler, a raw @rx.event handler, a bound call of an action, and a @ui.action and a
               @ui.job
        When: a ui.button and a raw ui.asks are given ui.confirm(acknowledge=[...]) for each; a page holding the
              @ui.custom one is started; the @ui.custom one gets a plain confirm= and a ui.confirm without boxes
        Then: the @ui.custom, raw and bound ones are refused at once, saying to use a plain confirm= or a lex.ui
              handler, and the page stops the start; the action and the job are accepted; a confirmation without
              boxes stays allowed on any handler
        """
        ticks = ui.confirm("Wipe the data?", acknowledge=["I exported it"])
        for name, handler in (("custom", AckDesk.wipe), ("raw", AckDesk.raw_wipe), ("bound", AckDesk.purge(3))):
            with self.subTest(handler=name):
                with self.assertRaises(TypeError) as wrong:
                    ui.button("Wipe", handler, confirm=ticks)
                self.assertIn("@ui.action or @ui.job", str(wrong.exception))
                self.assertIn("plain confirm=", str(wrong.exception))
                with self.assertRaises(TypeError):
                    ui.asks(handler, label="Wipe", confirm=ticks)

        @ui.page("/t1hm/wipe")
        def wipe():
            return ui.record(title="Wipe", sections=[ui.section("Data", ui.button("Wipe", AckDesk.wipe, confirm=ticks))])

        with self.assertRaises((TypeError, PageError)):
            self._start()
        ui.button("Purge", AckDesk.purge, 3, confirm=ticks)
        ui.button("Flush", AckDesk.flush, 3, confirm=ui.confirm("Flush the desk?", acknowledge=["I am sure"]))
        ui.button("Wipe", AckDesk.wipe, confirm="Wipe the data?")
        ui.button("Wipe", AckDesk.wipe, confirm=ui.confirm("Wipe the data?", irreversible=True))

    # -- 1.1459 -----------------------------------------------------------------------------------------------------
    def test_07_1459_options_from_the_state_are_a_field_or_a_computed_var(self):
        """
        Scenario 1.1459: ui.field(options=) taken from the state as an expression
        Given: forms whose choice takes its options from rx.cond(...), from an item of a dict, or from a filtered list
        When: the app starts with each
        Then: each stops the start, saying the options are a field or a computed var; a form whose options are a
              computed var starts, and a value the computed var does not hold is refused while one it holds is taken
        """
        shapes = {
            "cond": rx.cond(RegionDesk.area == "east", RegionDesk.regions, RegionDesk.open_regions),
            "dict item": RegionDesk.by_area[RegionDesk.area],
            "filtered": RegionDesk.regions[:1],
        }
        for name, options in shapes.items():
            with self.subTest(shape=name):
                declare._DECLARED.clear()
                rules._RECEIVES.clear()

                @ui.page("/t1hm/pick-" + name.replace(" ", "-"))
                def pick():
                    return ui.form(title="Pick", submit=RegionDesk.pick, fields=[ui.field("region", options=options)])

                with self.assertRaises(PageError) as wrong:
                    self._start()
                self.assertIn("computed var", str(wrong.exception))
        declare._DECLARED.clear()
        rules._RECEIVES.clear()

        @ui.page("/t1hm/pick")
        def pick_ok():
            return ui.form(title="Pick", submit=RegionDesk.pick,
                           fields=[ui.field("region", options=RegionDesk.open_regions)])

        self._start()

        async def steps_of(h):
            south = await (await h.send(RegionDesk, "pick", values={"region": "south"})).wait_all()
            north = await (await h.send(RegionDesk, "pick", values={"region": "north"})).wait_all()
            return south, north, dict((await h._state(State)).ui_invalid)

        _h, (_south, _north, _invalid) = self._session(steps_of, route="/t1hm/pick")
        self.assertEqual(DONE, [("pick", "north")], "only a value the browser was offered is taken")


    # -- 1.1461 -----------------------------------------------------------------------------------------------------
    def test_09_1461_a_queue_row_refused_without_words_says_why(self):
        """
        Scenario 1.1461: a @ui.queue row refused without words
        Given: a queue of three files; the function raises ui.Refuse("") for one and returns ui.Refuse("",
               title="Skipped") for another
        When: Start is pressed and the run ends
        Then: the first file is Done; the refused one is Failed with lex-app's standard sentence, the skipped one with
              its title -- never a failed row without words
        """
        from lex.lex_app.reflex.ui import queues
        from lex.lex_app.reflex.ui.pages.parts import Build
        from lex.lex_app.reflex.ui.pages.queueparts import QueueView

        queues.clear()
        SORT_TABLE.build(Build(page="sort", route="/t1hm/sort", caption="Files"))

        async def steps_of(h):
            await (await h.send(SortDesk, "sort_one")).wait_all()
            return dict((await h._state(QueueView)).queues)["SortDesk.sort_one"]

        _h, view = self._session(steps_of, route="/t1hm/sort")
        rows = {row["_key"]: (row["_status"], row["_words"]) for row in view["rows"]}
        self.assertEqual(rows, {"a.pdf": ("done", "sorted"), "b.txt": ("failed", STANDARD),
                                "c.doc": ("failed", "Skipped")})


class TestCluster01hm_PageTitle(FrameCase):
    """Cluster 1hm: a page title the server cannot read is not guessed."""

    def setUp(self) -> None:
        super().setUp()
        TITLED.clear()

    # -- 1.1460 -----------------------------------------------------------------------------------------------------
    def test_08_1460_opened_gets_a_state_title_only_when_the_server_reads_it_as_shown(self):
        """
        Scenario 1.1460: ui.frame(opened=) and a page title taken from the state
        Given: ui.frame(opened=remember); a page titled by a computed var, and one titled by an expression whose
               first field is another value (the order's code)
        When: anna opens each
        Then: the first is remembered with the computed var's value as the load left it; the second with no title --
              never the code
        """
        ui.frame(opened=remember)

        @ui.page("/t1hm/order")
        def order():
            return ui.record(title=TitleDesk.heading, load=TitleDesk.open,
                             sections=[ui.section("About", ui.text(TitleDesk.name))])

        @ui.page("/t1hm/coded")
        def coded():
            return ui.record(title=rx.cond(TitleDesk.code != "", TitleDesk.name, "New order"), load=TitleDesk.open,
                             sections=[ui.section("About", ui.text(TitleDesk.name))])

        declare.finalize()

        async def visit(route):
            async with testing.Harness(user="anna") as h:
                await h.open_tab(route)
                await (await h.send(State, "ui_open", page=route))
                deadline = time.monotonic() + 5
                while not any(one[0] == route for one in TITLED):
                    if time.monotonic() > deadline:
                        raise AssertionError(f"opened= was never called for {route}")
                    await asyncio.sleep(0.01)

        asyncio.run(visit("/t1hm/order"))
        asyncio.run(visit("/t1hm/coded"))
        self.assertEqual(dict(TITLED), {"/t1hm/order": "Order Seven", "/t1hm/coded": ""})


