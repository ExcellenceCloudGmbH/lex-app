"""lex.ui final review, fix batch B10, fix round 1: a guarded form leaves cleanly, every loop's dialogs have fixed
words, a button's values bind as Reflex binds them, and a form's action shows its news as it goes.

Intent: a guarded form (`ui.form(guard=True)`) whose submit sends the person on never asks "Leave without sending?"
after a success: the browser is sent on only once it has re-taken the form's snapshot -- the run's own updates carry
no navigation; they end with a script that waits two frames and then asks the server for it (`State.ui_go`), which
answers with the navigation once and only once. An unguarded form's navigation is sent at once, after the form is
marked sent. A button in a table's `expand=` details is drawn once per row like one in `row_actions`: its dialog
uses fixed words or the page does not build, and the refusal names the button readably. A button's values bind to
its handler's parameters in order, keyword-only ones included, as Reflex binds them; a `*args` handler is refused a
value, since Reflex cannot hand it one. A form's action that yields a toast or a download partway shows it then,
not at its end. A regression asks a person who has just sent a form whether to leave it, breaks a page in the
browser, refuses a handler that works or builds one that fails, or holds a form's news until the end.
Cluster 1ib -- scenarios 1.1577-1.1581. Type: U (pages built, events through ui.testing.Harness).
Covers: lex/lex_app/reflex/ui/handlers.py (the action's and the form job's ending: _held_goto), lex/lex_app/reflex/ui/
state.py (ui_go), lex/lex_app/reflex/ui/forms.py (GUARDED), lex/lex_app/reflex/ui/pages/forms.py (_guard, own_words),
lex/lex_app/reflex/ui/pages/table_parts.py (_parts), lex/lex_app/reflex/ui/pages/vocab.py (Button.takes_values).
Run: python -m lex pytest lex/test_project/tests/init/test_1ib_ui_page_vocabulary_round_1.py -v
"""

from __future__ import annotations

import asyncio
import threading

import pytest
from django.test import SimpleTestCase

from lex import ui
from lex.lex_app.reflex.ui import testing
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import State
from lex.test_project.tests.init.test_1hy_ui_page_vocabulary import _keys, _page, _payloads

pytestmark = pytest.mark.init

GATE = threading.Event()


class LeaveB10r(ui.State):
    got: str = ""
    items: list[dict[str, str]] = [{"id": "1", "name": "One"}]

    @ui.action
    def create(self, values):
        return ui.goto("/b10r/orders")

    @ui.job(stop_on_leave=True)
    def create_slowly(self, values):
        return ui.goto("/b10r/orders")

    @ui.action
    def create_plain(self, values):
        return ui.goto("/b10r/orders")

    @ui.action
    def report(self, values):
        yield ui.toast("Step 1 done")
        yield ui.download(data=b"a,b\n", filename="step1.csv")
        GATE.wait(5)
        yield ui.goto("/b10r/orders")

    @ui.rows
    def rows(self):
        return [{"id": "1", "name": "One"}]

    @ui.action
    def approve(self, key):
        self.got = repr(key)

    @ui.action
    def kw(self, *, mode="x"):
        self.got = repr(mode)

    @ui.action
    def kw_required(self, key, *, mode):
        self.got = repr((key, mode))

    @ui.action
    def star(self, *keys):
        self.got = repr(keys)


def _names(sent) -> list:
    """Each update's (changes ui_sent, its events' names), in order."""
    return [(any(name.startswith("ui_sent") for name in one.fields), [event.name for event in one.events])
            for one in sent]


class TestCluster01ib_PageVocabularyRound1(SimpleTestCase):

    def tearDown(self):
        GATE.set()

    # -- 1.1577 -------------------------------------------------------------------------------------
    def test_1_1577_a_guarded_form_sends_the_person_on_only_after_its_snapshot(self) -> None:
        """
        Scenario 1.1577 (review I-1): the browser re-takes the guard's snapshot before it is sent on.
        Given: guarded forms whose submit returns `ui.goto("/b10r/orders")` -- an action and a `stop_on_leave` job --
               and an unguarded one.
        When:  each is sent; then the browser's callback `State.ui_go` arrives, twice.
        Then:  the guarded runs' own updates carry no `_redirect`: the form is marked sent, then a `_call_script` that
               waits two animation frames and calls back `ui_go`; the first `ui_go` answers the `_redirect` to
               /b10r/orders, the second nothing. The unguarded form's `_redirect` comes at once, after it is marked
               sent.
        """
        ui.form(title="New order", submit=LeaveB10r.create, guard=True, fields=[ui.field("name")]).build(
            Build(page="b10r_new", route="/b10r/new"))
        ui.form(title="New order", submit=LeaveB10r.create_slowly, guard=True, fields=[ui.field("name")]).build(
            Build(page="b10r_new_slowly", route="/b10r/new-slowly"))
        ui.form(title="New order", submit=LeaveB10r.create_plain, fields=[ui.field("name")]).build(
            Build(page="b10r_plain", route="/b10r/plain"))

        async def send(route, handler):
            async with testing.Harness() as h:
                await h.open_tab(route)
                await (await h.send(LeaveB10r, handler, values={"name": "x"})).wait_all()
                await asyncio.sleep(0.1)
                own = list(h.sent)
                h.sent.clear()
                await (await h.send(State, "ui_go")).wait_all()
                first = list(h.events)
                h.sent.clear()
                await (await h.send(State, "ui_go")).wait_all()
                return own, first, list(h.events)

        for route, handler in (("/b10r/new", "create"), ("/b10r/new-slowly", "create_slowly")):
            with self.subTest(handler=handler):
                own, first, second = asyncio.run(send(route, handler))
                names = _names(own)
                self.assertNotIn("_redirect", [name for _, events in names for name in events])
                marked = next(i for i, (sent, _) in enumerate(names) if sent)
                script = next(i for i, (_, events) in enumerate(names) if "_call_script" in events)
                self.assertLess(marked, script, f"marked sent, then the script: {names}")
                code = next(event for one in own for event in one.events if event.name == "_call_script")
                self.assertIn("requestAnimationFrame", str(code.payload))
                self.assertIn("ui_go", str(code.payload))
                self.assertEqual([event.name for event in first], ["_redirect"])
                self.assertEqual(first[0].payload.get("path"), "/b10r/orders")
                self.assertEqual(second, [], "the navigation is handed out once")
        own, _, _ = asyncio.run(send("/b10r/plain", "create_plain"))
        names = _names(own)
        marked = next(i for i, (sent, _) in enumerate(names) if sent)
        redirect = next(i for i, (_, events) in enumerate(names) if "_redirect" in events)
        self.assertLess(marked, redirect)

    # -- 1.1578 -------------------------------------------------------------------------------------
    def test_1_1578_a_button_in_a_tables_details_has_fixed_words(self) -> None:
        """
        Scenario 1.1578 (review I-2): `expand=` is drawn once per row.
        Given: `expand=lambda row: [...]` holding a button labelled with the row's name and `confirm=`, and one with
               fixed words whose `ui.confirm` body shows the row's name; and one with fixed words and the row's key.
        When:  each table's page is built.
        Then:  the first two stop the start, saying to give the button fixed words; the third builds.
        """
        looped = (
            lambda row: [ui.button(row["name"], LeaveB10r.approve, row["id"], confirm="Sure?")],
            lambda row: [ui.button("Approve", LeaveB10r.approve, row["id"],
                                   confirm=ui.confirm("Sure?", body=[ui.note(row["name"])]))],
        )
        for index, expand in enumerate(looped):
            with self.subTest(case=index):
                with self.assertRaises(PageError) as wrong:
                    _page(f"/b10r/expand-{index}", ui.table(LeaveB10r.rows, columns=["name"], expand=expand))
                self.assertIn("fixed words", str(wrong.exception))
        _page("/b10r/expand-fixed", ui.table(LeaveB10r.rows, columns=["name"], expand=lambda row: [
            ui.button("Approve", LeaveB10r.approve, row["id"], confirm="Approve this row?")]))

    # -- 1.1579 -------------------------------------------------------------------------------------
    def test_1_1579_the_loop_refusal_names_the_button_readably(self) -> None:
        """
        Scenario 1.1579 (review m-1): a label from the item is named as such.
        Given: a button in `ui.each` labelled with the item's name, with `confirm=`.
        When:  its page is built.
        Then:  the refusal says the button's label comes from the item and names its handler; no Var's raw text.
        """
        with self.assertRaises(PageError) as wrong:
            _page("/b10r/each", ui.each(LeaveB10r.items, lambda item: ui.button(
                item["name"], LeaveB10r.approve, item["id"], confirm="Sure?")))
        said = str(wrong.exception)
        self.assertNotIn("<reflex.Var>", said)
        self.assertNotIn("_rx_state_", said)
        self.assertIn("whose label comes from the item", said)
        self.assertIn("approve", said)

    # -- 1.1580 -------------------------------------------------------------------------------------
    def test_1_1580_a_buttons_values_bind_as_reflex_binds_them(self) -> None:
        """
        Scenario 1.1580 (review m-2): keyword-only parameters and `*args`.
        Given: `kw(self, *, mode="x")`, `kw_required(self, key, *, mode)`, `star(self, *keys)`.
        When:  `kw` is placed bare and with "a"; `kw_required` with "k", "m"; `star` with "a", "b" and with "a".
        Then:  the `kw` and `kw_required` pages build, their compiled events name the values by parameter, and
               pressed as compiled the handlers receive them; `star` with values is refused, saying to name the
               parameters.
        """
        built = _page("/b10r/kw", ui.button("Bare", LeaveB10r.kw), ui.button("Given", LeaveB10r.kw, "a"),
                      ui.button("Both", LeaveB10r.kw_required, "k", "m"))
        self.assertEqual(sorted(map(sorted, map(_keys, _payloads(built, LeaveB10r, "kw")))), [[], ["mode"]])
        self.assertEqual([_keys(one) for one in _payloads(built, LeaveB10r, "kw_required")], [{"key", "mode"}])

        async def press(handler, **payload):
            async with testing.Harness() as h:
                await h.open_tab("/b10r/kw")
                await (await h.send(LeaveB10r, handler, **payload))
                return (await h.fields(LeaveB10r))["got"]

        self.assertEqual(asyncio.run(press("kw")), "'x'")
        self.assertEqual(asyncio.run(press("kw", mode="a")), "'a'")
        self.assertEqual(asyncio.run(press("kw_required", key="k", mode="m")), "('k', 'm')")
        for values in (("a", "b"), ("a",)):
            with self.subTest(values=values):
                with self.assertRaises(PageError) as wrong:
                    _page(f"/b10r/star-{len(values)}", ui.button("Star", LeaveB10r.star, *values))
                self.assertIn("*keys", str(wrong.exception))
                self.assertIn("Name", str(wrong.exception))

    # -- 1.1581 -------------------------------------------------------------------------------------
    def test_1_1581_a_forms_action_shows_its_news_as_it_goes(self) -> None:
        """
        Scenario 1.1581 (review m-3): only the navigation waits for the end.
        Given: a guarded form whose action yields a toast and a download, then waits, then returns `ui.goto`.
        When:  it is sent, and the browser's updates are read while the action waits.
        Then:  the toast and the download have reached the browser before the action ended (the form not yet
               marked sent); the navigation has not.
        """
        GATE.clear()
        ui.form(title="Report", submit=LeaveB10r.report, guard=True, fields=[ui.field("name")]).build(
            Build(page="b10r_report", route="/b10r/report"))

        async def scenario():
            async with testing.Harness() as h:
                await h.open_tab("/b10r/report")
                future = await h.send(LeaveB10r, "report", values={"name": "x"})
                for _ in range(250):
                    if any(event.name == "_download" for event in h.events):
                        break
                    await asyncio.sleep(0.02)
                during = _names(h.sent)
                GATE.set()
                await future.wait_all()
                return during

        during = asyncio.run(scenario())
        names = [name for _, events in during for name in events]
        self.assertIn("_download", names, f"the download reached the browser while the action ran: {during}")
        self.assertTrue(any("toast" in name or "call" in name for name in names), during)
        self.assertNotIn("_redirect", names)
        self.assertFalse(any(sent for sent, _ in during), "the form is not marked sent before the action ended")
