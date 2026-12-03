"""lex.ui batch M: a refusal shown in place offers its button; a one-section record, a wide table and a searched grid.

Intent: a press's refusal can offer a way on -- "Reload page" after a sign-in ended -- in its toast. The same refusal
of a table's read, of a section's or part's load, of a page by its rule (``requires=``), or of a form, is shown in
place, where it offered nothing: the person read "Your session has ended." with no way on but the browser's. A
``ui.Refuse(action=ui.button(...))`` -- raised by a handler, or answered (returned or raised) by a ``@ui.rule`` --
now offers its button wherever the refusal shows, and the button runs on the server's terms: the handler is a
declared ``@ui.action``/``@ui.job``, noted by the server with the refusal (the browser names only the place), and it
asks its own ``requires=`` as any button does. A regression drops the button, lets the browser name a handler or its
values, runs the handler past its ``requires=``, or keeps the button after a read that succeeded.

And three places where lex.ui's default layout fell short: a record of one section drew an "On this page" column of
one entry (~230 px taken from the section); a wide grouped table in a record scrolled sideways at 1440 px while its
text columns could have shared the width; a searched ``ui.cards`` grid that found nothing said "Nothing here yet --
Nothing has been added here yet." under the page's own "No ... matches" line. Before and after screenshots of a
neutral demo (invented data): batch M's report.
Cluster 1iu -- scenarios 1.1966-1.1974. Type: U (Reflex's own event processor through ui.testing; parts built and
compiled; lex-app's stylesheet and the docs read).
Covers: lex/lex_app/reflex/ui/results.py (Refuse action=, _toast_action), lex/lex_app/reflex/ui/handlers.py
(Outcome.action, _classify, _toast, _ask, _NotPermitted, check_page_requires, declared_handler),
lex/lex_app/reflex/ui/offers.py, lex/lex_app/reflex/ui/state.py (ui_offers, ui_offered, _ui_start),
lex/lex_app/reflex/ui/runs.py (mark_started, mark_finished), lex/lex_app/reflex/ui/rows.py (failure),
lex/lex_app/reflex/data.py (ReadAgain refused_offer/run_offer, _fetch_page), lex/lex_app/reflex/ui/pages/rows_table.py
(_all), lex/lex_app/reflex/ui/pages/tables.py (read_failed), lex/lex_app/reflex/ui/pages/kinds.py (states,
without_section_nav), lex/lex_app/reflex/shell.py (_decided), lex/lex_app/reflex/ui/pages/forms.py (_refusal),
lex/lex_app/reflex/ui/pages/cards.py, lex/lex_app/reflex/ui/pages/finds.py (grid_says_nothing_found),
lex/lex_app/reflex/_js/lex_rfds.css, docs_site/content (the pages that say it).
Run: python -m lex pytest lex/test_project/tests/init/test_1iu_ui_batch_m.py -v
"""

from __future__ import annotations

import asyncio
import pathlib
import re

import pytest
import reflex as rx
from django.test import SimpleTestCase
from reflex.compiler.compiler import compile_page

from lex import ui
from lex.lex_app.reflex.design import lex_head_components
from lex.lex_app.reflex.ui import results, testing
from lex.lex_app.reflex.ui.pages import declare, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1eb_ui_frame_nav import FrameCase

pytestmark = pytest.mark.init

ROOT = pathlib.Path(__file__).resolve().parents[4]
ENDED = "Your session has ended."
PRESSED: list = []


def _text(component) -> str:
    return str(component) + "\n".join(component._get_all_hooks())


def _css() -> str:
    """lex-app's stylesheet as every page's head carries it, on one line."""
    return re.sub(r"\s+", " ", "\n".join(str(one) for one in lex_head_components()).replace("\\n", " "))


def _reload():
    return ui.button("Reload page", IuDesk.reload_page)


class IuDesk(ui.State):
    """A neutral order desk whose session can end: every refusal offers "Reload page"."""

    open_orders: bool = False

    @ui.action
    def reload_page(self):
        PRESSED.append("reload")
        return ui.script("window.location.reload()")

    @ui.action(requires=ui.permission("lex_app.Order", "restore"))
    def restore(self, key: int):
        PRESSED.append(("restore", key))

    @ui.action
    def send(self):
        raise ui.Refuse(ENDED, title="Not sent", action=_reload())

    @ui.action
    def save(self, values):
        raise ui.Refuse(ENDED, action=_reload())

    @ui.action
    def save_kept(self, values):
        raise ui.Refuse(ENDED, action=_reload())

    @ui.action
    def look(self):
        PRESSED.append("look")

    @ui.rows
    def late_orders(self):
        raise ui.Refuse(ENDED, action=ui.button("Reload page", IuAside.reload_page))

    @ui.rows
    def orders(self):
        if self.open_orders:
            return [{"id": 1, "name": "Order 1"}]
        raise ui.Refuse(ENDED, action=_reload())


class IuAside(ui.State):
    """Another state's handler for a table's refusal: pressing it does not make the table read again."""

    @ui.action
    def reload_page(self):
        PRESSED.append("aside")
        return ui.script("window.location.reload()")


class IuLedger(ui.State):
    """A part whose load is refused, offering another handler with a value -- one that asks its own requires=."""

    figures: list[str] = []

    @ui.load
    def open(self):
        raise ui.Refuse("The ledger is closed for the night.", action=ui.button("Restore order 7", IuDesk.restore, 7))


@ui.rule
def session_alive(user, params):
    """The north is open; the east's rule raises its refusal; every other region answers with it."""
    if params.get("region") == "north":
        return True
    if params.get("region") == "east":
        raise ui.Refuse(ENDED, action=_reload())
    return ui.Refuse(ENDED, action=_reload())


class IuGuarded(ui.State):
    done: str = ""

    @ui.action(requires=session_alive)
    def close(self):
        self.done = "closed"


def _session(steps, url="/", **harness):
    async def scenario():
        async with testing.Harness(**harness) as h:
            await h.open_tab(url)
            return await steps(h)

    return asyncio.run(scenario())


def _orders_table() -> type:
    table = ui.table(IuDesk.orders, columns=["name"])
    table.build(Build(page="orders", route="/t1iu/orders", caption="Orders"))
    return rows_table._CACHE_BY_TABLE[table]


class TestCluster01iu_RefusalOffers(SimpleTestCase):
    """1.1966-1.1969: ui.Refuse(action=) -- checked where written, in a press's toast, in a table, in a part, a form."""

    def setUp(self) -> None:
        PRESSED.clear()

    # -- 1.1966 --------------------------------------------------------
    def test_1_1966_a_refusals_button_is_checked_and_a_press_carries_it_in_its_toast(self) -> None:
        """
        Scenario 1.1966: ui.Refuse(action=) written, and a press refused with it.
        Given: ui.Refuse(..., action=ui.button("Reload page", IuDesk.reload_page)); and buttons a refusal cannot offer
               (a link, a button that opens a page or asks first, a hidden one, a raw value that is no plain value).
        When:  each is made; the action IuDesk.send raises the refusal.
        Then:  the refusal holds ("Reload page", the handler, ()); each wrong button is refused with what to write; the
               press's toast is headed by the title, says the sentence and carries the button -- RFDS's toast action
               sending IuDesk.reload_page.
        """
        refusal = ui.Refuse(ENDED, action=ui.button("Reload page", IuDesk.reload_page))
        self.assertEqual((refusal.action[0], refusal.action[2]), ("Reload page", ()))
        self.assertIs(refusal.action[1], IuDesk.reload_page)
        self.assertEqual(ui.Refuse(ENDED).action, (), "without action= it offers nothing, as before")
        for wrong, says in ((ui.link("Open", href="https://example.com"), "takes a ui.button"),
                            (ui.button("Ask", IuDesk.reload_page, confirm="Reload?"), "asks nothing first"),
                            (ui.button("Hidden", IuDesk.reload_page, visible=False), "always shown"),
                            (ui.button("Restore", IuDesk.restore, [7]), "text, a number, true/false or None")):
            with self.subTest(says=says), self.assertRaises((TypeError, ValueError)) as caught:
                ui.Refuse(ENDED, action=wrong)
            self.assertIn("ui.Refuse(action=)", str(caught.exception))
            self.assertIn(says, str(caught.exception))
        pressed = testing.run(IuDesk, "send")
        (toast,) = pressed.toasts
        self.assertEqual((toast.message, toast.description, toast.tone), ("Not sent", ENDED, "warning"))
        # Fix round 1 (M-1): the toast's button sends only its place; the server keeps the handler (1.1976).
        self.assertEqual((toast.action[0], toast.action[2], toast.offer), ("Reload page", ("toast:1",), "toast:1"))
        self.assertIs(toast.action[1], State.ui_offered)
        (event,) = results.to_events([toast])
        self.assertIn("Reload page", str(event))
        self.assertIn("ui_offered", str(event), "RFDS's toast sends the place of the offer")
        self.assertNotIn("iu_desk.reload_page", str(event), "never the handler itself")

    # -- 1.1967 --------------------------------------------------------
    def test_1_1967_a_tables_refused_read_offers_the_button_and_the_server_runs_it(self) -> None:
        """
        Scenario 1.1967: a table over a @ui.rows handler whose read is refused with a button.
        Given: IuDesk.orders raises ui.Refuse(ENDED, action=Reload page) until the desk's orders are open.
        When:  the table appears; its button is pressed (run_offer); the orders open and Try again reads again; the
               button is pressed once more.
        Then:  the table shows the sentence, and its button's words reach the browser (refused_offer) while the
               handler stays on the server; the press runs IuDesk.reload_page; a read that succeeds removes the button
               and a press then runs nothing; the built table draws RFDS's message with Try again and the button,
               bound to the table's own run_offer.
        """
        state = _orders_table()

        async def steps(h):
            await (await h.send(state, "open"))
            shown = await h._state(state)
            refused = (shown.error, shown.refused_offer, list(shown._refused_offer))
            await (await h.send(state, "run_offer")).wait_all()
            after_press = list(PRESSED)
            await h.set_fields(IuDesk, open_orders=True)
            await (await h.send(state, "retry"))
            shown = await h._state(state)
            read = (shown.error, shown.refused_offer, list(shown._refused_offer))
            await (await h.send(state, "run_offer")).wait_all()
            return refused, after_press, read, list(PRESSED)

        refused, after_press, read, last = _session(steps, url="/t1iu/orders")
        self.assertEqual(refused[:2], (ENDED, "Reload page"), "the sentence, and the button's words")
        self.assertEqual(refused[2][1], [], "the handler and its values are kept on the server")
        self.assertTrue(refused[2][0].endswith("IuDesk.reload_page"))
        self.assertEqual(after_press, ["reload"], "the press runs the offered handler")
        self.assertEqual(read, ("", "", []), "a read that succeeds: no error, no button")
        self.assertEqual(last, ["reload"], "and the button runs nothing more")
        drawn = _text(ui.table(IuDesk.orders, columns=["name"]).build(
            Build(page="orders", route="/t1iu/orders", caption="Orders")))
        for needle in ("refused_offer", "run_offer", '"data-lex-offer":"true"', '"data-rfds-part":"data-table-retry"',
                       "The data could not be loaded"):
            with self.subTest(needle=needle):
                self.assertIn(needle, drawn)

    # -- 1.1968 --------------------------------------------------------
    def test_1_1968_a_parts_refused_load_offers_the_button_run_by_its_own_requires(self) -> None:
        """
        Scenario 1.1968: a section's load refused with a button that runs another handler with a value.
        Given: IuLedger.open raises ui.Refuse(..., action=ui.button("Restore order 7", IuDesk.restore, 7)); restore
               requires lex_app.Order:restore.
        When:  the load runs; the place's button is pressed (State.ui_offered) by a person with the permission and by
               one without; a place that offers nothing is pressed; the load runs again and succeeds the second time.
        Then:  the part's failure is the sentence and State.ui_offers holds the button's words at the load's key (the
               handler and 7 only in the server's _ui_offers); with the permission restore(7) runs, without it the
               press is denied by restore's own requires= and nothing runs; a place with nothing runs nothing; a new
               run of the load removes the button; the section draws it beside Try again.
        """
        key = "IuLedger.open"

        async def steps(h):
            await (await h.send(IuLedger, "open"))
            ui_state = await h._state(State)
            noted = (dict(ui_state.ui_failed).get(key), dict(ui_state.ui_offers).get(key),
                     list(dict(ui_state._ui_offers).get(key) or []))
            await (await h.send(State, "ui_offered", place=key)).wait_all()
            await (await h.send(State, "ui_offered", place="Nowhere.at_all")).wait_all()
            return noted, [o.kind for o in h.outcomes]

        noted, kinds = _session(steps, grants=["lex_app.Order:restore"])
        self.assertEqual(noted[:2], ("The ledger is closed for the night.", "Restore order 7"))
        self.assertTrue(noted[2][0].endswith("IuDesk.restore") and noted[2][1] == [7], noted[2])
        self.assertEqual(PRESSED, [("restore", 7)], "the server ran the noted handler with its value")
        self.assertEqual(kinds, ["refused"], "only the load's refusal; the place that offers nothing ran nothing")
        PRESSED.clear()
        _, kinds = _session(steps)
        self.assertEqual(PRESSED, [], "the offered handler's own requires= holds")
        self.assertEqual(kinds, ["refused", "denied"])

        async def again(h):
            await (await h.send(IuLedger, "open"))
            from lex.lex_app.reflex.ui import runs

            ui_state = await h._state(State)
            runs.mark_started(ui_state, key, "")
            return dict(ui_state.ui_offers), dict(ui_state._ui_offers)

        self.assertEqual(_session(again), ({}, {}), "a new run of the load: the button goes with the failure")
        drawn = _text(ui.embed(ui.section("Ledger", ui.text("Figures."), load=IuLedger.open), name="ledger_1iu"))
        for needle in ('ui_offers_rx_state_?.["IuLedger.open"]', "ui_offered", '"data-lex-offer":"true"', "Try again"):
            with self.subTest(needle=needle):
                self.assertIn(needle, drawn)

    # -- 1.1969 --------------------------------------------------------
    def test_1_1969_a_forms_refusal_shows_its_button_above_the_submit(self) -> None:
        """
        Scenario 1.1969: a form's handler refuses with a button.
        Given: a ui.form whose submit IuDesk.save raises ui.Refuse(ENDED, action=Reload page).
        When:  the form is sent; the button is pressed.
        Then:  the refusal is kept for the form (not a toast) and the button's words at the handler's key; the press
               runs IuDesk.reload_page; the form draws the button inside its refusal, above the submit button.
        """
        drawn = _text(ui.form(title="Save", fields=[ui.field("note")], submit=IuDesk.save).build(
            Build(page="save_1iu", route="/t1iu/save")))           # the handler is the form's submit from here on

        async def steps(h):
            await (await h.send(IuDesk, "save", values={"note": "x"}))
            fields = await h.fields(IuDesk)
            ui_state = await h._state(State)
            kept = (dict(fields["ui_refused"]), dict(ui_state.ui_offers))
            await (await h.send(State, "ui_offered", place="IuDesk.save")).wait_all()
            return kept, [r for r in h.results if isinstance(r, results.Toast)]

        (refused, offered), toasts = _session(steps)
        self.assertEqual(refused, {"IuDesk.save": {"title": "", "message": ENDED}})
        self.assertEqual(offered, {"IuDesk.save": "Reload page"})
        self.assertEqual(PRESSED, ["reload"])
        self.assertEqual(toasts, [], "shown in the form, not also as a toast")
        offer = drawn.index('ui_offers_rx_state_?.["IuDesk.save"]')
        self.assertLess(offer, drawn.index('"data-slot":"rfds-form-actions"'), "inside the refusal, above the submit")


class TestCluster01iu_RuleOffers(FrameCase):
    """1.1970: a @ui.rule answers with ui.Refuse(action=): on the page's notice and on a guarded press."""

    def setUp(self) -> None:
        super().setUp()
        PRESSED.clear()

    # -- 1.1970 --------------------------------------------------------
    def test_1_1970_a_rules_refusal_offers_its_button_on_the_page_and_on_a_press(self) -> None:
        """
        Scenario 1.1970: requires= a rule that returns -- or raises -- ui.Refuse(action=).
        Given: a page /t1iu/regions/[region] that requires session_alive (north granted; east raises the refusal;
               every other region returns it) and an action guarded by the same rule.
        When:  the page is compiled; the person opens it on the south, the east and the north; on the south the
               page's button is pressed; the guarded action is pressed on the south.
        Then:  the compiled page draws the button under the no-access notice; refused, the notice says the rule's
               sentence and State.ui_offers holds the button's words at "page:<route>" (raised as returned: a refusal,
               not a failure); the press runs IuDesk.reload_page; granted, nothing is offered; the guarded press is
               denied with the sentence and its toast carries the button; a model table and a rows table on the page,
               whose reads ask the page's rule, show the sentence, offer the button and run it.
        """
        route = "/t1iu/regions/[region]"

        @ui.page(route, requires=session_alive)
        def region_page():
            return ui.record(title="Region", sections=[ui.section("About", ui.text("The region."))])

        declare.finalize()
        _, module = compile_page(route, self.page_named(route)())
        for needle in ("rfds-access-denied", "ui_offers", "ui_offered", '"data-lex-offer":"true"'):
            with self.subTest(needle=needle):
                self.assertIn(needle, module)

        async def visit(h, press: bool):
            await (await h.send(State, "ui_open", page=route))
            ui_state = await h._state(State)
            seen = (dict(ui_state.ui_access).get(route, {}).get("message"),
                    dict(ui_state.ui_offers).get(f"page:{route}"))
            if press:
                await (await h.send(State, "ui_offered", place=f"page:{route}")).wait_all()
                await (await h.send(IuGuarded, "close"))
            return seen, list(h.outcomes), [r for r in h.results if isinstance(r, results.Toast)]

        def opened(region, press=False):
            return _session(lambda h: visit(h, press), url=f"/t1iu/regions/{region}", user="anna",
                            params={"region": region})

        (south, outcomes, toasts) = opened("south", press=True)
        self.assertEqual(south, (ENDED, "Reload page"), "the rule's sentence on the notice, its button offered")
        self.assertEqual(PRESSED, ["reload"], "the page's button runs the noted handler")
        self.assertEqual([(o.kind, o.message) for o in outcomes], [("denied", ENDED)], "the guarded press is denied")
        (toast,) = toasts
        self.assertEqual((toast.message, toast.action[0]), (ENDED, "Reload page"), "its toast offers the button")
        self.assertEqual(opened("east")[0], (ENDED, "Reload page"), "raised by the rule: the same refusal")
        self.assertEqual(opened("north")[0], ("", None), "granted: no sentence, nothing is offered")

        # The page's tables ask its rule before every read (their events can be sent by name): a model table and a
        # rows table refused by it offer the rule's button beside Try again, and run it.
        from lex.lex_app.reflex.ui import guard
        from lex.test_project.tests.init.models import UiCustomer

        on_page = Build(page="region_page", route=route, requires=tuple(guard.normalise(session_alive)))
        model_table, rows_table_ = ui.table(UiCustomer, columns=["name"]), ui.table(IuDesk.orders, columns=["name"])
        model_table.build(on_page)
        rows_table_.build(on_page)
        states = (rows_table._CACHE_BY_TABLE[model_table], rows_table._CACHE_BY_TABLE[rows_table_])

        async def tables(h):
            await h.set_fields(IuDesk, open_orders=True)       # the rows handler itself would answer
            seen = []
            for state in states:
                await (await h.send(state, "open", **({"scope": {}} if state is states[0] else {})))
                shown = await h._state(state)
                seen.append((shown.error, shown.refused_offer))
                await (await h.send(state, "run_offer")).wait_all()
            return seen

        PRESSED.clear()
        seen = _session(tables, url="/t1iu/regions/south", user="anna", params={"region": "south"})
        self.assertEqual(seen, [(ENDED, "Reload page"), (ENDED, "Reload page")], "a model table and a rows table")
        self.assertEqual(PRESSED, ["reload", "reload"], "each table's button runs the rule's handler")


class TestCluster01iu_BatchMLook(SimpleTestCase):
    """1.1971-1.1974: one section, a wide table, a searched grid, and the docs."""

    # -- 1.1971 --------------------------------------------------------
    def test_1_1971_a_record_of_one_section_draws_no_section_list(self) -> None:
        """
        Scenario 1.1971: "On this page" with one entry.
        Given: a ui.record of one section, one of one section shown by a state value, and one of two sections.
        When:  each is built.
        Then:  a record of one section has no "On this page" list (RFDS's rfds-object-nav), so no 200 px column
               beside the section: the section takes the width; one shown by a state value still builds, the
               section drawn while the value holds; two sections keep the list.
        """
        one = _text(ui.record(title="Alder Fittings", sections=[ui.section("Details", ui.text("Valves."))]).build(
            Build(page="one_1iu", route="/t1iu/one")))
        self.assertNotIn("rfds-object-nav", one)
        self.assertIn("rfds-object-section", one, "the section itself is there")
        shown = _text(ui.record(title="Alder Fittings", sections=[
            ui.section("Details", ui.text("Valves."), visible=IuDesk.open_orders)]).build(
            Build(page="shown_1iu", route="/t1iu/shown")))
        self.assertNotIn("rfds-object-nav", shown)
        self.assertIn("open_orders", shown, "drawn while the state value holds")
        two = _text(ui.record(title="Alder Fittings", sections=[
            ui.section("Details", ui.text("Valves.")), ui.section("Orders", ui.text("Weekly."))]).build(
            Build(page="two_1iu", route="/t1iu/two")))
        self.assertIn("rfds-object-nav", two, "two sections keep their list")

    # -- 1.1972 --------------------------------------------------------
    def test_1_1972_a_wide_tables_text_columns_share_the_width_before_it_scrolls(self) -> None:
        """
        Scenario 1.1972: a grouped table of seven columns inside a record at 1440 px.
        Given: lex-app's stylesheet.
        When:  it is read.
        Then:  a text cell may wrap between its words (white-space normal, never broken inside a word) so the
               columns share the table's width before it scrolls; a number, amount, share or date cell (RFDS's
               rfds-num) keeps its one line; the earlier rule that kept every cell on one line is gone.
        """
        css = _css()
        self.assertIn("html .rfds-data-table tbody td.rfds-cell:not(.rfds-detail-cell, .rfds-num) { white-space: "
                      "normal; overflow-wrap: normal; word-break: normal; }", css)
        self.assertIn("html .rfds-data-table tbody td.rfds-cell.rfds-num:not(.rfds-detail-cell) { white-space: "
                      "nowrap; }", css)
        self.assertNotIn("html .rfds-data-table tbody td.rfds-cell:not(.rfds-detail-cell) { white-space: nowrap; }",
                         css)

    # -- 1.1973 --------------------------------------------------------
    def test_1_1973_a_searched_grid_that_found_nothing_says_one_line(self) -> None:
        """
        Scenario 1.1973: an empty ui.cards grid after a search.
        Given: a grid searched by a ui.find box, alone; the same grid followed by a part with
               found_in(otherwise="No supplier matches ..."); and a grid that is not searched.
        When:  each page is built.
        Then:  a searched grid with no match shows lex.ui's one quiet line "Nothing matches ..." while the search
               holds text, the empty grid's "Nothing here yet" only without one; followed by found_in(otherwise=),
               the page's own sentence is the one line and the grid says nothing of its own; an unsearched grid
               keeps its empty state.
        """
        class IuSuppliers(ui.State):
            @ui.rows
            def suppliers(self):
                return []

        def page(otherwise: bool):
            find = ui.find("Search suppliers")
            parts = [ui.cards(IuSuppliers.suppliers, title="name", facts=["city"], search=find)]
            if otherwise:
                parts.append(ui.text("On the approved list.", visible=find.found_in(
                    IuSuppliers.suppliers, otherwise="No supplier matches “{text}”.")))
            return ui.record(title="Suppliers", sections=[ui.section("Search", find), ui.section("Suppliers", *parts)])

        alone = _text(page(False).build(Build(page="alone_1iu", route="/t1iu/alone")))
        self.assertIn("Nothing matches “{text}”.", alone, "the grid's own line")
        self.assertIn('"data-lex-nothing-found":"cards"', alone)
        self.assertIn("Nothing has been added here yet.", alone, "the empty state stays for a grid not searched yet")
        alone_line = alone.index('"data-lex-nothing-found":"cards"')
        self.assertLess(alone.rfind("query", 0, alone_line), alone_line, "under the search's text")
        followed = _text(page(True).build(Build(page="followed_1iu", route="/t1iu/followed")))
        self.assertNotIn('"data-lex-nothing-found":"cards"', followed, "the page's own sentence is the one line")
        self.assertIn("No supplier matches", followed)
        plain = _text(ui.record(title="Suppliers", sections=[ui.section("Suppliers", ui.cards(
            IuSuppliers.suppliers, title="name", facts=["city"]))]).build(Build(page="plain_1iu", route="/t1iu/plain")))
        self.assertNotIn("Nothing matches", plain)
        self.assertIn("Nothing has been added here yet.", plain)

    # -- 1.1974 --------------------------------------------------------
    def test_1_1974_the_docs_say_what_batch_m_changed(self) -> None:
        """
        Scenario 1.1974: the docs.
        Given: the docs site's pages.
        When:  they are read.
        Then:  the refusal's button is said where refusals are (a press, a table, a part, a form, a page's rule, and
               the error page that leaves it out); a rule may answer with ui.Refuse; one section draws no "On this
               page"; text columns wrap before a table scrolls; a searched grid's one line.
        """
        content = ROOT / "docs_site" / "content"
        said = {
            "let-people-act/clicks.md": ("action=ui.button(\"Reload page\",", "in a table whose read it refused",
                                         "in a form's refusal", "the error page", "asks its own `requires=`"),
            "show-your-data/on-open.md": ("beside **Try again**", "leaves it out"),
            "who-can-do-what/permissions.md": ("A `ui.Refuse` is an answer too", "Raised, it is the rule's answer"),
            "show-your-data/one-record.md": ("A record of one section has no \"On this page\" list",),
            "show-your-data/tables.md": ("a text cell wraps between its words",),
            "show-your-data/list.md": ("Nothing matches “zz”.", "that line is the only one"),
        }
        for page, needles in said.items():
            text = re.sub(r"\s+", " ", (content / page).read_text())
            for needle in needles:
                with self.subTest(page=page, needle=needle):
                    self.assertIn(needle, text)


async def _offers(h) -> dict:
    return dict((await h._state(State)).ui_offers)


async def _press(h, place: str) -> None:
    await (await h.send(State, "ui_offered", place=place)).wait_all()


class TestCluster01iu_OfferLifetime(SimpleTestCase):
    """1.1975-1.1977 (fix round 1, M-1, m-2): an offer lives only while its refusal is shown there, and once."""

    def setUp(self) -> None:
        PRESSED.clear()

    # -- 1.1975 --------------------------------------------------------
    def test_1_1975_an_offer_goes_with_its_visit_runs_once_and_only_on_its_page(self) -> None:
        """
        Scenario 1.1975: a form's and a part's refusal offer their button; the person presses, moves on, comes back.
        Given: a form (IuDesk.save) and a kept form (ui.form(keep=True), IuDesk.save_kept) on /t1iu/forms, both refusing
               with "Reload page"; a part whose load (IuLedger.open) refuses offering restore(7).
        When:  the part's button is pressed twice; both forms refuse and another page is opened (a new visit); the
               plain form's button is pressed from there, then the kept form's; the person returns to /t1iu/forms, the
               kept form refuses again, the person leaves and returns, and presses its button twice.
        Then:  a press takes the offer: restore(7) runs once for two presses; a new visit takes every offer of the
               last page but a kept form's, whose refusal stays shown with it; that one pressed from another page runs
               nothing (and is taken); back on its page it runs once, and a second press runs nothing.
        """
        ui.form(title="Save", fields=[ui.field("note")], submit=IuDesk.save).build(
            Build(page="forms_1iu", route="/t1iu/forms"))
        ui.form(title="Keep", fields=[ui.field("note")], submit=IuDesk.save_kept, keep=True).build(
            Build(page="kept_1iu", route="/t1iu/forms"))

        async def steps(h):
            seen = {}
            await (await h.send(State, "ui_open", page="/t1iu/forms"))
            await (await h.send(IuLedger, "open"))
            await _press(h, "IuLedger.open")
            await _press(h, "IuLedger.open")
            seen["part"] = list(PRESSED)
            await (await h.send(IuDesk, "save", values={"note": "x"}))
            await (await h.send(IuDesk, "save_kept", values={"note": "x"}))
            seen["refused"] = sorted(await _offers(h))
            await (await h.send(State, "ui_open", page="/t1iu/other"))
            seen["new visit"] = sorted(await _offers(h))
            await _press(h, "IuDesk.save")
            await _press(h, "IuDesk.save_kept")
            seen["elsewhere"] = (list(PRESSED), sorted(await _offers(h)))
            await (await h.send(State, "ui_open", page="/t1iu/forms"))
            await (await h.send(IuDesk, "save_kept", values={"note": "x"}))
            await (await h.send(State, "ui_open", page="/t1iu/other"))
            await (await h.send(State, "ui_open", page="/t1iu/forms"))
            seen["kept"] = sorted(await _offers(h))
            await _press(h, "IuDesk.save_kept")
            await _press(h, "IuDesk.save_kept")
            seen["back"] = list(PRESSED)
            return seen

        seen = _session(steps, grants=["lex_app.Order:restore"])
        self.assertEqual(seen["part"], [("restore", 7)], "two presses, one run: the press takes the offer")
        self.assertEqual(seen["refused"], ["IuDesk.save", "IuDesk.save_kept"])
        self.assertEqual(seen["new visit"], ["IuDesk.save_kept"], "a new visit keeps only a kept form's offer")
        self.assertEqual(seen["elsewhere"], ([("restore", 7)], []),
                         "pressed after the visit, or from another page: nothing runs, and the offer is taken")
        self.assertEqual(seen["kept"], ["IuDesk.save_kept"], "the kept form's refusal and button stay with it")
        self.assertEqual(seen["back"], [("restore", 7), "reload"], "on its page: once; the second press runs nothing")

    # -- 1.1976 --------------------------------------------------------
    def test_1_1976_a_toasts_offer_lives_as_long_as_the_toast(self) -> None:
        """
        Scenario 1.1976: a press refused with a button, shown as a toast.
        Given: IuDesk.send, which refuses with "Reload page"; IuDesk.look, a plain action.
        When:  send is pressed; its key and its toast's place are pressed; send is pressed twice more; look is pressed;
               send again and its toast is closed (ui_offer_drop).
        Then:  a press's refusal is no offer in place (its key runs nothing); the toast's place runs reload_page once
               (a second press nothing); a newer refusal's toast replaces the older one's offer; the next press (look)
               takes the toast's offer; the toast's close takes it; closing a place that is no toast's takes nothing;
               the toast as RFDS gets it sends the place on its button and drops it on its close.
        """
        async def steps(h):
            seen = {}
            await (await h.send(IuDesk, "send"))
            seen["first"] = await _offers(h)
            await _press(h, "IuDesk.send")
            await _press(h, "toast:1")
            await _press(h, "toast:1")
            seen["once"] = list(PRESSED)
            await (await h.send(IuDesk, "send"))
            await (await h.send(IuDesk, "send"))
            seen["replaced"] = await _offers(h)
            await _press(h, "toast:2")
            await (await h.send(IuDesk, "look"))
            seen["pressed on"] = await _offers(h)
            await (await h.send(IuDesk, "send"))
            await (await h.send(State, "ui_offer_drop", place="IuLedger.open"))
            seen["not a toast"] = await _offers(h)
            await (await h.send(State, "ui_offer_drop", place="toast:4"))
            seen["closed"] = await _offers(h)
            await _press(h, "toast:4")
            seen["after"] = list(PRESSED)
            return seen

        seen = _session(steps)
        self.assertEqual(seen["first"], {"toast:1": "Reload page"}, "only the toast's offer: nothing at its key")
        self.assertEqual(seen["once"], ["reload"], "its key runs nothing; the toast's place once")
        self.assertEqual(seen["replaced"], {"toast:3": "Reload page"}, "one toast offer at a time: the newest")
        self.assertEqual(seen["pressed on"], {}, "the next press takes it")
        self.assertEqual(seen["not a toast"], {"toast:4": "Reload page"}, "a close names a toast's place only")
        self.assertEqual(seen["closed"], {}, "the toast's close takes it")
        self.assertEqual(seen["after"], ["reload", "look"], "no older toast's button ran")
        (event,) = results.to_events([results.Toast("Not sent", "warning", ENDED,
                                                    action=("Reload page", State.ui_offered, ("toast:9",)),
                                                    offer="toast:9")])
        for needle in ("ui_offered", "toast:9", "ui_offer_drop", "onDismiss"):
            with self.subTest(needle=needle):
                self.assertIn(needle, str(event))

    # -- 1.1977 --------------------------------------------------------
    def test_1_1977_a_tables_offer_runs_once_for_its_person_on_its_page(self) -> None:
        """
        Scenario 1.1977: a table whose read was refused with a button.
        Given: the late orders table (IuDesk.late_orders refuses offering IuAside.reload_page) on /t1iu/orders.
        When:  its button is pressed twice; the read is refused again and another person signs in on the tab through
               a project's own resolver (lex.ui's context.set_user_id_of, no hand-over of the tab), who presses it;
               the read is refused again and the tab opens another page, where it is pressed.
        Then:  two presses run it once; the other person's press runs nothing and drops the offer; pressed on another
               page it runs nothing and the offer goes.
        """
        from lex.lex_app.reflex.ui import context

        table = ui.table(IuDesk.late_orders, columns=["name"])   # its button runs another state's handler: no re-read
        table.build(Build(page="late_orders", route="/t1iu/orders", caption="Late orders"))
        state = rows_table._CACHE_BY_TABLE[table]

        async def steps(h):
            seen = {}
            await (await h.send(State, "ui_open", page="/t1iu/orders"))
            await (await h.send(state, "open"))
            for _ in range(2):
                await (await h.send(state, "run_offer")).wait_all()
            seen["twice"] = list(PRESSED)
            await (await h.send(state, "retry"))
            previous = context.set_user_id_of(lambda one: "bob")
            try:
                await (await h.send(state, "run_offer")).wait_all()
                shown = await h._state(state)
                seen["bob"] = (list(PRESSED), shown.refused_offer, list(shown._refused_offer))
            finally:
                context.set_user_id_of(previous)
            await (await h.send(state, "retry"))
            await (await h.send(State, "ui_open", page="/t1iu/other"))
            await (await h.send(state, "run_offer")).wait_all()
            shown = await h._state(state)
            seen["elsewhere"] = (list(PRESSED), shown.refused_offer)
            return seen

        seen = _session(steps, url="/t1iu/orders")
        self.assertEqual(seen["twice"], ["aside"], "two presses, one run")
        self.assertEqual(seen["bob"], (["aside"], "", []), "another person: nothing runs, the offer is dropped")
        self.assertEqual(seen["elsewhere"], (["aside"], ""), "another page: nothing runs, the offer goes")
