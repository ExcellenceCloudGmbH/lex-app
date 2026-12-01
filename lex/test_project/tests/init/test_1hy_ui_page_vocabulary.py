"""lex.ui final review, fix batch B10: the page vocabulary -- a button sends what its author wrote, nothing else.

Intent: a `ui.button` sends its handler the values written after it, and nothing of the browser's click: a parameter
the button leaves out receives its default (`def export(self, fmt="csv")` placed bare receives "csv", with or without
a type hint), in the button itself and in its `confirm=` dialog; a parameter without a default that the button does
not give stops the start, naming it. A dialog's `check=` takes exactly the values its button passes, or the start
stops; `opens=` runs the dialog's submit, so a handler among the button's values is refused when the button is
written. A guarded form whose submit sends the person on (`return ui.goto(...)`) is clean again in the same update,
so "Leave without sending?" is never asked after a successful send -- for an action and for a job that stops on
leave. A `confirm=`/`ask=` dialog is drawn once for every copy of a button in `ui.each` or a table's rows, so a button
there whose dialog would use the item's words (its label, its question, the body of `ui.confirm`) stops the start
with "give the button fixed words". With `ui.frame(denied_as_missing=True)` a refused raw page's browser tab says
what a missing page's does whatever the order its module and `ui.frame()` were run in, and a refused load reaches
the browser as a missing page: kind "missing", no refusal words in its state, the not-found tab title. The page
actions' placement is what RFDS's header draws -- one primary action and room for one button, two or more others go
into "More actions" -- and the docs say so; a list page's search is kept in the address for a `@ui.rows` table.
A regression hands Reflex's click to a handler, sends a typed handler's page into a build error, opens a dialog
whose check always fails, asks "Leave without sending?" after a send, breaks a looped page with a
ReferenceError, or names a refused page in its tab.
Cluster 1hy -- scenarios 1.1551-1.1560. Type: U.
Covers: lex/lex_app/reflex/ui/pages/vocab.py (Button.click, Button._render, pressed, button, Each),
lex/lex_app/reflex/ui/pages/forms.py (dialog, _acknowledged, own_words), lex/lex_app/reflex/ui/pages/dialogs.py
(opened), lex/lex_app/reflex/ui/pages/tables.py (_row_actions), lex/lex_app/reflex/ui/handlers.py (the action's and
the job's ending), lex/lex_app/reflex/shell.py (lex_page, decide_titles), lex/lex_app/reflex/ui/pages/declare.py
(install), lex/lex_app/reflex/ui/state.py (error_page, error_title), lex/lex_app/reflex/ui/pages/kinds.py (record,
list_ docstrings).
Run: python -m lex pytest lex/test_project/tests/init/test_1hy_ui_page_vocabulary.py -v
"""

from __future__ import annotations

import asyncio
import re
from pathlib import Path
from unittest.mock import patch

import pytest
import reflex as rx
import rfds
from django.contrib.auth.models import Group
from django.test import SimpleTestCase
from reflex_base.registry import RegistrationContext

from lex import ui
from lex.lex_app.reflex import shell
from lex.lex_app.reflex.ui import handlers, testing
from lex.lex_app.reflex.ui.pages import declare, frame, links, rows_table
from lex.lex_app.reflex.ui.pages.parts import Build, PageError
from lex.lex_app.reflex.ui.state import ERROR_ROUTE, State

pytestmark = pytest.mark.init

DOCS = Path(__file__).resolve().parents[4] / "docs_site" / "content"


class ButtonsB10(ui.State):
    """Handlers with parameters a button leaves out, and the dialogs' checks and submits."""

    got: str = ""

    @ui.action
    def export(self, fmt="csv"):
        self.got = repr(fmt)

    @ui.action
    def export_typed(self, fmt: str = "csv"):
        self.got = repr(fmt)

    @ui.action
    def approve(self, key, note=""):
        self.got = repr((key, note))

    @ui.action
    def delete(self, key):
        self.got = repr(key)

    @ui.action
    def can_edit(self):
        return None

    @ui.action
    def can_edit_row(self, key):
        return None

    @ui.action
    def can_edit_key(self, key):
        return None

    @ui.action
    def set_note(self, key, values):
        return None

    @ui.action
    def set_title(self, values):
        return None

    @ui.action
    def set_label(self, key, values):
        return None

    @ui.action
    def set_owner(self, key, values):
        return None


NO_KEY_CHECK = ui.dialog("Change the note", fields=[ui.field("note")], submit=ButtonsB10.set_note,
                         check=ButtonsB10.can_edit)
KEY_CHECK = ui.dialog("Change the title", fields=[ui.field("title")], submit=ButtonsB10.set_title,
                      check=ButtonsB10.can_edit_row)
FITTING = ui.dialog("Change the label", fields=[ui.field("label")], submit=ButtonsB10.set_label,
                    check=ButtonsB10.can_edit_key)
OWNER = ui.dialog("Change the owner", fields=[ui.field("owner")], submit=ButtonsB10.set_owner)


class FormsB10(ui.State):
    @ui.action
    def create(self, values):
        return ui.goto("/b10/orders")

    @ui.job(stop_on_leave=True)
    def create_slowly(self, values):
        return ui.goto("/b10/orders")


class LoopB10(ui.State):
    items: list[dict[str, str]] = [{"id": "1", "name": "One"}, {"id": "2", "name": "Two"}]

    @ui.action
    def remove(self, key):
        return None

    @ui.action
    def drop(self, key, values):
        return None

    @ui.action
    def purge(self, key):
        return None

    @ui.rows
    def rows(self):
        return [{"id": "1", "name": "One"}]


class VaultB10(ui.State):
    figures: list[str] = []

    @ui.load(requires=ui.read(Group))
    def open(self):
        self.figures = ["12"]


class ActionsB10(ui.State):
    @ui.action
    def close(self):
        return None

    @ui.action
    def export(self):
        return None

    @ui.action
    def remind(self):
        return None

    @ui.rows
    def funds(self):
        return [{"id": "1", "name": "One"}]


def _page(route: str, *parts):
    return ui.record(title="Orders", sections=[ui.section("Orders", *parts)]).build(
        Build(page=route.strip("/").replace("/", "_"), route=route))


def _bracket_end(text: str, start: int) -> int:
    """Index of the bracket closing the one at ``start``."""
    depth, quote, i = 0, None, start
    while i < len(text):
        c = text[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
        elif c in "([{":
            depth += 1
        elif c in ")]}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _payloads(component, state, handler: str) -> list[str]:
    """The payload of every compiled event of ``state.handler`` in ``component``, as JavaScript."""
    text = str(component)
    name = f'ReflexEvent("{state.get_full_name()}.{handler}", '
    found, at = [], text.find(name)
    while at >= 0:
        start = at + len(name)
        found.append(text[start:_bracket_end(text, start) + 1])
        at = text.find(name, start)
    return found


def _keys(payload: str) -> set[str]:
    return set(re.findall(r'\["(\w+)"\] :', payload))


def _recording(h) -> list:
    """Every update the harness's browser receives: (the ui_sent values it changes, its events' names)."""
    seen: list = []
    original = h._sink.emit_update

    async def emit(update, token, **kwargs):
        delta = getattr(update, "delta", None) or {}
        sent = [value for values in delta.values() for name, value in values.items() if name.startswith("ui_sent")]
        events = [getattr(event, "name", str(event)) for event in (getattr(update, "events", None) or [])]
        seen.append((sent, events))
        return await original(update, token, **kwargs)

    h._sink.emit_update = emit
    return seen


class TestCluster01hy_PageVocabulary(SimpleTestCase):

    # -- 1.1551 -------------------------------------------------------------------------------------
    def test_1_1551_a_button_never_hands_the_click_to_its_handler(self) -> None:
        """
        Scenario 1.1551: what a button sends is what its author wrote.
        Given: `export(self, fmt="csv")`, the same with `fmt: str = "csv"`, and `approve(self, key, note="")`.
        When:  each is placed on a button -- bare, typed, with one value, and bare with `confirm=` -- the page is
               built, and the compiled event is sent as the browser sends it.
        Then:  the typed handler's page builds; no compiled event carries the click (no `client_x`) or a value for a
               parameter the button left out; `export` and `export_typed` receive "csv", `approve` ("k1", "").
        """
        built = _page("/b10/buttons",
                      ui.button("Export", ButtonsB10.export),
                      ui.button("Export typed", ButtonsB10.export_typed),
                      ui.button("Approve", ButtonsB10.approve, "k1"),
                      ui.button("Export all", ButtonsB10.export, confirm="Export every order?"))
        sent = {name: _payloads(built, ButtonsB10, name) for name in ("export", "export_typed", "approve")}
        self.assertGreaterEqual(len(sent["export"]), 2, "the bare button and the confirmation's button")
        for name, payloads in sent.items():
            self.assertTrue(payloads, f"{name}: compiled")
            for payload in payloads:
                self.assertNotIn("client_x", payload, f"{name}: the click is not sent")
        self.assertEqual([_keys(one) for one in sent["export"]], [set()] * len(sent["export"]),
                         "export: fmt is left to its default, in the button and in its confirmation")
        self.assertEqual([_keys(one) for one in sent["export_typed"]], [set()])
        self.assertEqual([_keys(one) for one in sent["approve"]], [{"key"}], "approve: only the value written")

        async def press(handler, **payload):
            async with testing.Harness() as h:
                await h.open_tab("/b10/buttons")
                await (await h.send(ButtonsB10, handler, **payload))
                return (await h.fields(ButtonsB10))["got"]

        self.assertEqual(asyncio.run(press("export")), "'csv'")
        self.assertEqual(asyncio.run(press("export_typed")), "'csv'")
        self.assertEqual(asyncio.run(press("approve", key="k1")), "('k1', '')")

    # -- 1.1552 -------------------------------------------------------------------------------------
    def test_1_1552_a_parameter_the_button_does_not_give_stops_the_start(self) -> None:
        """
        Scenario 1.1552: a handler's parameter without a default needs its value on the button.
        Given: `delete(self, key)`.
        When:  it is placed bare, with its value, and with two values.
        Then:  bare and with two values the page does not build, naming the handler, `key` and how to give the
               value; with its value it builds.
        """
        for given in ((), ("k1", "k2")):
            with self.subTest(values=given):
                with self.assertRaises(PageError) as wrong:
                    _page("/b10/delete", ui.button("Delete", ButtonsB10.delete, *given,
                                                   confirm="Delete this order?"))
                said = str(wrong.exception)
                for words in ("Delete", "delete", "key", "after the handler"):
                    self.assertIn(words, said)
        _page("/b10/delete-ok", ui.button("Delete", ButtonsB10.delete, "k1", confirm="Delete this order?"))

    # -- 1.1553 -------------------------------------------------------------------------------------
    def test_1_1553_a_dialogs_check_takes_the_buttons_values(self) -> None:
        """
        Scenario 1.1553: a dialog's check is called with its button's values.
        Given: a dialog whose check takes no value, one whose check takes `key`, and one whose check and submit
               both take `key`.
        When:  the first is opened by a button passing a key, the second by a button passing none, the third by a
               button passing one.
        Then:  the first two pages do not build, naming the check and the values; the third builds.
        """
        for button, check in ((ui.button("Edit note", "k1", opens=NO_KEY_CHECK), "can_edit"),
                              (ui.button("Edit title", opens=KEY_CHECK), "can_edit_row")):
            with self.subTest(check=check):
                with self.assertRaises(PageError) as wrong:
                    _page(f"/b10/{check}", button)
                said = str(wrong.exception)
                self.assertIn(check, said)
                self.assertIn("the button's values", said)
        _page("/b10/fitting", ui.button("Edit label", "k1", opens=FITTING))

    # -- 1.1554 -------------------------------------------------------------------------------------
    def test_1_1554_opens_with_a_handler_is_refused_where_the_button_is_written(self) -> None:
        """
        Scenario 1.1554: `opens=` runs the dialog's submit.
        Given: a dialog.
        When:  a button is written with a handler, or a handler's call, among its values and `opens=`.
        Then:  `ui.button` refuses it at once, saying the dialog's submit runs and to leave the handler out.
        """
        for value in (ButtonsB10.export, ButtonsB10.delete("k1")):
            with self.subTest(value=str(value)[:40]):
                with self.assertRaises(TypeError) as wrong:
                    ui.button("Edit owner", value, "k1", opens=OWNER)
                self.assertIn("leave the handler out", str(wrong.exception))

    # -- 1.1555 -------------------------------------------------------------------------------------
    def test_1_1555_a_guarded_form_sending_the_person_on_is_clean_first(self) -> None:
        """
        Scenario 1.1555: no "Leave without sending?" after a successful send.
        Given: guarded forms (`guard=True`) whose submit returns `ui.goto(...)`: an action, and a job that stops when
               the page is left.
        When:  each is sent.
        Then:  the form is clean (its `ui_sent` changes) in an update the browser receives before the redirect
               (Reflex sends a handler's changes and its events as separate updates, in the order they happen).
        """
        ui.form(title="New order", submit=FormsB10.create, guard=True, fields=[ui.field("name")]).build(
            Build(page="b10_new", route="/b10/new"))
        ui.form(title="New order", submit=FormsB10.create_slowly, guard=True, fields=[ui.field("name")]).build(
            Build(page="b10_new_slowly", route="/b10/new-slowly"))

        async def send(route, handler):
            async with testing.Harness() as h:
                await h.open_tab(route)
                seen = _recording(h)
                await (await h.send(FormsB10, handler, values={"name": "x"})).wait_all()
                await asyncio.sleep(0.1)
                return seen

        for route, handler in (("/b10/new", "create"), ("/b10/new-slowly", "create_slowly")):
            with self.subTest(handler=handler):
                seen = asyncio.run(send(route, handler))
                redirect = next(i for i, (_, events) in enumerate(seen) if "_redirect" in events)
                clean = next((i for i, (sent, _) in enumerate(seen) if sent), None)
                self.assertIsNotNone(clean, "the form is clean again")
                self.assertLess(clean, redirect, f"marked sent before the browser is sent on: {seen}")

    # -- 1.1556 -------------------------------------------------------------------------------------
    def test_1_1556_a_looped_buttons_dialog_has_fixed_words(self) -> None:
        """
        Scenario 1.1556: one dialog serves every copy of a looped button.
        Given: buttons in `ui.each` and in a table's rows whose dialog would show the item's words -- the label of a
               `confirm=` button, the label of an `ask=` button, the body of a `ui.confirm` -- and a button with fixed
               words passing the item's key.
        When:  their pages are built.
        Then:  the first three stop the start, saying to give the button fixed words; the last builds, with one
               dialog for every item.
        """
        looped = (
            ui.each(LoopB10.items, lambda item: ui.button(item["name"], LoopB10.remove, item["id"],
                                                          confirm="Remove this item?")),
            ui.table(LoopB10.rows, columns=["name"], row_actions=lambda row: [
                ui.button(row["name"], LoopB10.drop, row["id"], ask=[ui.field("reason")])]),
            ui.each(LoopB10.items, lambda item: ui.button("Purge", LoopB10.purge, item["id"], confirm=ui.confirm(
                "Purge this item?", body=[ui.note(item["name"])]))),
        )
        for index, part in enumerate(looped):
            with self.subTest(part=index):
                with self.assertRaises(PageError) as wrong:
                    _page(f"/b10/looped-{index}", part)
                self.assertIn("fixed words", str(wrong.exception))
        built = _page("/b10/looped-fixed", ui.each(LoopB10.items, lambda item: ui.button(
            "Remove", LoopB10.remove, item["id"], confirm="Remove this item?")))
        single = _page("/b10/single", ui.button("Remove", LoopB10.remove, "1", confirm="Remove this item?"))
        self.assertEqual(str(built).count("Remove this item?"), str(single).count("Remove this item?"),
                         "one dialog for every item, as for a single button")

    # -- 1.1557 -------------------------------------------------------------------------------------
    def test_1_1557_a_refused_raw_pages_tab_title_whatever_the_order(self) -> None:
        """
        Scenario 1.1557: the tab of a refused raw page names nothing.
        Given: a raw `lex_page` behind a permission, declared before `ui.frame(denied_as_missing=True)` (its module
               imported first), and the app's error page.
        When:  lex-app installs the app.
        Then:  the raw page's title is the not-found title until the opener grants, as if the frame had come
               first; the error page's title is the not-found title for a missing (or concealed) page.
        """
        registry = RegistrationContext.ensure_context()       # Reflex's own; the pages added here leave after
        before = len(registry.decorated_pages)
        self.addCleanup(lambda: registry.decorated_pages.__delitem__(slice(before, None)))
        for target in (patch.dict(declare._DECLARED, clear=True), patch.dict(handlers._PAGES),
                       patch.dict(links._REFLEX_PAGES, clear=True), patch.object(shell, "_NAV", []),
                       patch.dict(shell._PLACES, clear=True), patch.object(frame, "_FRAME", None),
                       patch.object(declare, "_APP", declare._APP)):
            target.start()
            self.addCleanup(target.stop)

        def secret_figures():
            return rfds.card(rx.text("The figures."), title="Figures")

        shell.lex_page("/b10/secret", title="Secret figures", requires="auth.Group:read")(secret_figures)
        ui.frame(denied_as_missing=True)
        added: list = []

        class App:                                  # what install() uses of Reflex's app (one exists per process)
            def add_page(self, page, **kwargs):
                added.append(kwargs)

            def register_lifespan_task(self, task):
                return None

        with patch("lex.lex_app.reflex.ui.state.check_app_routes", lambda app: None):
            declare.install(App())
        titles = {kwargs["route"]: kwargs.get("title") for _render, kwargs in registry.decorated_pages[before:]}
        self.assertIsInstance(titles["/b10/secret"], rx.Var, "decided by the opener's answer")
        self.assertIn(shell.not_found_title(), str(titles["/b10/secret"]))
        self.assertIn("Secret figures", str(titles["/b10/secret"]), "and its own once granted")
        error = next(kwargs for kwargs in added if kwargs["route"] == ERROR_ROUTE)
        self.assertIn(shell.not_found_title(), str(error["title"]), "the error page of a missing page")

    # -- 1.1558 -------------------------------------------------------------------------------------
    def test_1_1558_a_refused_load_reaches_the_browser_as_a_missing_page(self) -> None:
        """
        Scenario 1.1558: with denied_as_missing a refused load is a missing page, also in the browser's state.
        Given: `ui.frame(denied_as_missing=True)` and a page whose load requires Group:read.
        When:  a user without the grant opens it; and the same without the switch.
        Then:  the error page is told kind "missing" with no words of the refusal; without the switch, "denied"
               with the refusal's sentence.
        """
        handlers.register_page("/b10/vault", [VaultB10.open], [], "")

        async def visit():
            async with testing.Harness(user="carl") as h:
                await h.open_tab("/b10/vault")
                data = {**testing._router_data("/b10/vault"), "sid": "s1"}
                await (await h.send(State, "ui_open", _router_data=data, page="/b10/vault")).wait_all()
                return (await h.fields(State))["ui_error"], list(h.outcomes)

        with patch.object(frame, "_FRAME", None):
            ui.frame(denied_as_missing=True)
            concealed, outcomes = asyncio.run(visit())
        self.assertEqual([one.kind for one in outcomes], ["denied"], "refused on the server")
        self.assertEqual(concealed, {"kind": "missing", "title": "", "message": "", "path": "/b10/vault"})
        with patch.object(frame, "_FRAME", None):
            told, outcomes = asyncio.run(visit())
        self.assertEqual(told["kind"], "denied")
        self.assertEqual(told["message"], outcomes[0].message, "without the switch the refusal is said")

    # -- 1.1559 -------------------------------------------------------------------------------------
    def test_1_1559_page_actions_are_placed_as_rfds_draws_them_and_the_docs_say_so(self) -> None:
        """
        Scenario 1.1559: one primary action, room for one more button, the others in "More actions".
        Given: page actions [export, remind], [export, remind, close], [close (dangerous), export] and
               [a link, export].
        When:  a record page places them; the docs and the `ui.record` docstring are read.
        Then:  [export, remind]: the primary and a button; three: the primary and two menu entries; a dangerous or
               link first is no primary, so with one more there are two actions besides it -- both go into the menu,
               as RFDS's header draws two or more of them; every place that tells the rule says it that way.
        """
        def placed(*actions):
            kind = ui.record(title="Fund", sections=[ui.section("Details", ui.text("x"))], actions=list(actions))
            return [type(one).__name__ for one in kind._buttons(Build(page="fund", route="/b10/fund"))]

        export, remind = ui.button("Export", ActionsB10.export), ui.button("Remind", ActionsB10.remind)
        close = ui.button("Close", ActionsB10.close, tone="danger", confirm="Close this fund?")
        self.assertEqual(placed(export, remind), ["Button", "Fragment"])
        self.assertEqual(placed(export, remind, close), ["Button", "RfdsMenuItem", "RfdsMenuItem"])
        self.assertEqual(placed(close, export), ["RfdsMenuItem", "RfdsMenuItem"])
        self.assertEqual(placed(ui.link("Rules", href="https://reflex.dev/docs/"), export),
                         ["RfdsMenuItem", "RfdsMenuItem"])
        rule = "besides the primary one"
        self.assertIn(rule, " ".join(ui.record.__doc__.split()))
        for page in ("show-your-data/one-record.md", "show-your-data/list.md", "let-people-act/buttons-and-links.md"):
            text = " ".join((DOCS / page).read_text().split())
            self.assertIn(rule, text, page)
            self.assertNotIn("after the first two", text, page)

    # -- 1.1560 -------------------------------------------------------------------------------------
    def test_1_1560_a_list_pages_search_in_the_address_is_a_rows_tables(self) -> None:
        """
        Scenario 1.1560: which list page keeps its search in `?q=`.
        Given: a list page over a `@ui.rows` handler with search.
        When:  it is built, and list.md is read.
        Then:  its table keeps the search in `q`; list.md says so for a `@ui.rows` table or `ui.cards`, and that a
               model table's search is not kept in the address.
        """
        table = ui.table(ActionsB10.funds, columns=["name"], search=True)
        ui.list(title="Funds", table=table).build(Build(page="b10_funds", route="/b10/funds"))
        self.assertEqual(rows_table._CACHE_BY_TABLE[table].query_param, "q")
        text = " ".join((DOCS / "show-your-data" / "list.md").read_text().split())
        self.assertIn("over a `@ui.rows` handler (or `ui.cards`)", text)
        self.assertIn("A model table's search is not kept in the address", text)
