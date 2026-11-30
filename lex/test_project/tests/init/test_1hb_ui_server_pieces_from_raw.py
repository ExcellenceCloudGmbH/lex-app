"""ui.area_of, ui.area_for_request and ui.private.read: raw Reflex code reaches lex.ui's server pieces.

Intent: a tool keeps its working data in a ui.workspace area, but parts of its page are still raw -- a raw state's
handler, an RFDS grid served by a block route -- and must read and write the same area, for the same tab and person,
without lex.ui handlers as go-betweens; a raw handler must read a ui.private value of the page. The tab and the
person are always the server's: a raw state's own tab and signed-in person, or the person from lex-app's session
cookie with the tab only choosing among that person's areas. A regression gives a raw handler another tab's or
another person's area, makes areas for whoever asks a route, or hands raw code a private value that is gone.
Cluster 1hb -- scenarios 1.1365-1.1367. Type: U.
Covers: lex/lex_app/reflex/ui/workspace.py (area_of, area_for_request), lex/lex_app/reflex/ui/private.py (read).
Run: python -m lex pytest lex/test_project/tests/init/test_1hb_ui_server_pieces_from_raw.py -v
"""

from __future__ import annotations

import asyncio

import pytest
import reflex as rx
from django.test import SimpleTestCase
from starlette.requests import Request

from lex import ui
from lex.lex_app.reflex.ui import context, private, testing, workspace

pytestmark = pytest.mark.init

TOOL = ui.workspace("t1hb-tool")
SEEN: list = []


class ToolPage(ui.State):
    """The lex.ui side of a tool: it reads what the raw side wrote, and keeps a private report."""

    _report: list = ui.private()

    @ui.action
    def look(self):
        SEEN.append(("look", self.workspace(TOOL).get("folder")))

    @ui.action
    def keep_report(self):
        self._report = ["Fund A: 3 documents"]


class RawPicker(rx.State):
    """A raw Reflex state of the same page."""

    @rx.event
    def pick(self, folder: str):
        ui.area_of(TOOL, self)["folder"] = folder

    @rx.event
    def peek(self):
        SEEN.append(("peek", ui.area_of(TOOL, self).get("folder")))

    @rx.event
    async def report(self):
        try:
            SEEN.append(("report", ui.private.read(await self.get_state(ToolPage), "_report")))
        except ui.Refuse as gone:
            SEEN.append(("gone", gone.message))


def _from(token: str) -> dict:
    """What a browser's event carries: its page and its tab's token (Reflex's client token)."""
    return {"pathname": "/t1hb", "asPath": "/t1hb", "query": {}, "token": token}


def _request(tab: str = "", query: str = "") -> Request:
    headers = [(b"x-reflex-client-token", tab.encode())] if tab else []
    return Request({"type": "http", "method": "POST", "path": "/_rfds/grid/t1hb", "headers": headers,
                    "query_string": query.encode()})


def _as(who: str):
    async def principal(request):
        return who

    return principal


class TestCluster01hb_ServerPiecesFromRaw(SimpleTestCase):
    """Cluster 1hb: workspace areas and private values from raw code."""

    def setUp(self):
        workspace.clear()
        private.clear()
        SEEN.clear()

    def test_01_1365_a_raw_handler_reaches_the_tab_and_persons_area(self):
        """
        Scenario 1.1365: ui.area_of(WS, state)
        Given: a raw state's handler writing the chosen folder into the tool's area, a lex.ui action reading it
        When: anna's tab picks a folder; the action reads; another tab of anna's and bob on that tab read; nobody is
              signed in when the raw handler runs
        Then: the action sees the folder (one area for the tab and person); another tab and another person see none;
              with nobody signed in the raw handler is refused in plain words and no area is made
        """

        async def pick_and_look(user: str, token: str, folder: str | None):
            async with testing.Harness(user=user, token=token) as h:
                await h.open_tab("/t1hb")
                if folder is not None:
                    await (await h.send(RawPicker, "pick", folder=folder, _router_data=_from(token)))
                await (await h.send(ToolPage, "look", _router_data=_from(token)))
                await (await h.send(RawPicker, "peek", _router_data=_from(token)))
                await asyncio.sleep(0.05)

        asyncio.run(pick_and_look("anna", "tab-a", "Contracts"))
        asyncio.run(pick_and_look("anna", "tab-b", None))
        asyncio.run(pick_and_look("bob", "tab-a", None))
        self.assertEqual(SEEN, [("look", "Contracts"), ("peek", "Contracts"), ("look", None), ("peek", None),
                                ("look", None), ("peek", None)])
        anon = RawPicker.__new__(RawPicker)
        before = len(workspace._AREAS)
        previous = context.set_user_id_of(lambda state: "")
        try:
            with self.assertRaises(ui.Refuse) as nobody:
                ui.area_of(TOOL, anon)
        finally:
            context.set_user_id_of(previous)
        self.assertIn("Nobody is signed in", nobody.exception.message)
        self.assertEqual(len(workspace._AREAS), before, "no area is made for nobody")
        with self.assertRaises(TypeError):
            ui.area_of("t1hb-tool", anon)

    def test_02_1366_a_block_route_reads_the_persons_area_named_by_the_tab(self):
        """
        Scenario 1.1366: await ui.area_for_request(WS, request)
        Given: anna's area for tab-a holding rows
        When: a grid's block route asks as anna with the tab in RFDS's header, and with ?lex_tab=; as bob naming
              anna's tab; with nobody signed in; without a tab; for a tab with no area
        Then: anna gets her area (the same object a handler reaches) both ways; bob, nobody, no tab and no area get
              None; asking never makes an area
        """
        mine = workspace.reach_for(TOOL, tab="tab-a", owner="anna")
        mine["rows"] = [{"id": 1}]
        ask = lambda request, who: asyncio.run(ui.area_for_request(TOOL, request, _principal=_as(who)))  # noqa: E731
        self.assertIs(ask(_request("tab-a"), "anna"), mine)
        self.assertIs(ask(_request(query="lex_tab=tab-a"), "anna"), mine)
        before = len(workspace._AREAS)
        self.assertIsNone(ask(_request("tab-a"), "bob"), "another person names anna's tab: nothing")
        self.assertIsNone(ask(_request("tab-a"), ""), "nobody signed in")
        self.assertIsNone(ask(_request(), "anna"), "no tab named")
        self.assertIsNone(ask(_request("tab-z"), "anna"), "no area for that tab")
        self.assertEqual(len(workspace._AREAS), before, "a request never makes an area")
        mine.drop()
        self.assertIsNone(ask(_request("tab-a"), "anna"), "a dropped area is gone")

    def test_03_1367_a_raw_handler_reads_a_private_value(self):
        """
        Scenario 1.1367: ui.private.read(state, "_field")
        Given: a lex.ui action keeping a private report, a raw handler reading it through the ui.State
        When: anna keeps the report and the raw handler reads; the value is then gone (the process forgot it); a
              field that is no private one is named
        Then: the raw handler gets the report; once gone it is refused in the words reading the field uses; a wrong
              name is refused listing the private fields
        """

        async def scenario():
            async with testing.Harness(user="anna", token="tab-r") as h:
                await h.open_tab("/t1hb")
                await (await h.send(ToolPage, "keep_report", _router_data=_from("tab-r")))
                await (await h.send(RawPicker, "report", _router_data=_from("tab-r")))
                private.clear()
                await (await h.send(RawPicker, "report", _router_data=_from("tab-r")))
                await asyncio.sleep(0.05)
                with self.assertRaises(TypeError) as wrong:
                    ui.private.read(await h._state(ToolPage), "_nothing")
                return str(wrong.exception)

        wrong = asyncio.run(scenario())
        self.assertEqual(SEEN[0], ("report", ["Fund A: 3 documents"]))
        self.assertEqual(SEEN[1][0], "gone")
        self.assertIn("no longer available", SEEN[1][1])
        self.assertIn("_report", wrong)
