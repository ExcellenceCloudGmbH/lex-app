"""A reviewed job named like one in test_1gi_ui_forms_review_fixes, in another module (scenario 1.1279).

Reflex allows two states with the same class name in different modules; a review armed for one's job must never
start the other's.
"""

from __future__ import annotations

from lex import ui

SENT: list = []


class Sender(ui.State):
    """The twin: its own reviewed send."""

    def _summary(self, plan: str):
        return [ui.fact("Plan", plan)]

    @ui.job(confirm=ui.review("Send the twin's plan", summary="_summary"))
    def send(self, plan: str):
        SENT.append(("twin", plan))
