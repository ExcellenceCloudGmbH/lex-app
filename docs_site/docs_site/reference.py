"""API reference pages, generated from lex.ui's exports and their docstrings."""

import inspect

from lex import ui

GROUPS: dict[str, tuple[str, ...]] = {
    "pages": ("page", "dashboard", "reflex_page", "embed", "raw_build", "opens", "asks", "frame", "record", "list", "form",
              "calculation", "field", "step", "repeat", "steps", "fields", "field_rows", "check"),
    "parts": ("section", "table", "column", "fact", "text", "each", "status", "custom", "custom_block",
              "button", "link", "switch", "address", "message", "messages", "note", "help", "stat", "stats",
              "outcome", "job_progress", "progress", "progress_of", "dialog", "confirm", "menu", "reveal", "lines_of",
              "preview", "next_bar", "cards", "toggle", "chips", "switch_filter", "queue_table", "export",
              "pick", "find", "keys"),
    "state": ("State", "private", "action", "job", "load", "rows", "running", "failed", "loaded", "cancel", "refresh",
              "workspace", "area_of", "area_for_request", "StagedFile", "review", "summary", "Stopped", "keep",
              "queue", "hold", "matches", "view_as", "Person"),
    "results": ("toast", "goto", "download", "scroll_to", "script", "open_dialog", "lines", "line", "results", "follow",
                "Refuse", "NotFound", "ApiError", "PageError"),
    "permissions": ("read", "create", "edit", "delete", "signed_in", "permission", "rule"),
    "testing": ("testing",),
}
TITLES = {"pages": "Pages and page kinds", "parts": "Parts", "state": "State and handlers",
          "results": "Results and errors", "permissions": "Permissions", "testing": "Testing"}

def undocumented() -> list[str]:
    listed = {n for group in GROUPS.values() for n in group}
    return sorted(set(ui.__all__) - listed)


def _signature(name: str, obj) -> str:
    if inspect.ismodule(obj):
        return f"from lex.ui import {name}"
    try:
        return f"ui.{name}{inspect.signature(obj)}".replace("'", "")
    except (TypeError, ValueError):
        return f"ui.{name}"


def page_source(group: str) -> str:
    parts = [f"---\ntitle: {TITLES[group]}\ndescription: lex.ui's {TITLES[group].lower()}, from the code.\n---\n"]
    for name in GROUPS[group]:
        obj = getattr(ui, name)
        doc = inspect.cleandoc(inspect.getdoc(obj) or "No docstring yet.")
        parts.append(f"## ui.{name}\n\n```python\n{_signature(name, obj)}\n```\n\n{doc}\n")
    return "\n".join(parts)
