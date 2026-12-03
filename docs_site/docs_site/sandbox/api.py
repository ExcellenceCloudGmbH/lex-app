"""``self.api`` in the docs: lex-app's API methods over a tab's copy of the sample data.

Filters take the forms a handler writes (``field``, ``field__icontains``, ``__gte``, ``__lte``,
``__in``); ``ordering`` is a field, ``-`` first for descending, comma-separated for more.
``all`` is lex.ui's own, reading page after page through this ``list``.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from docs_site.sandbox.models import MODELS
from docs_site.sandbox.store import TabData
from lex.lex_app.reflex.data import LexApiError, is_control
from lex.lex_app.reflex.ui.context import Api, Rows, record_keys


def _matches(row: Mapping[str, Any], key: str, wanted: Any) -> bool:
    field, _, op = key.partition("__")
    value = row.get(field)
    if op == "":
        return value == wanted
    if op == "icontains":
        return str(wanted).lower() in str(value or "").lower()
    if op == "gte":
        return value is not None and value >= wanted
    if op == "lte":
        return value is not None and value <= wanted
    if op == "in":
        return value in list(wanted)
    raise LexApiError(400, f"the sandbox has no filter {key!r}")


class SandboxApi:
    def __init__(self, tab: TabData):
        self._tab = tab

    def _rows(self, model: Any) -> tuple[type, list[dict]]:
        name = getattr(model, "__name__", str(model))
        if MODELS.get(name) is not model:
            raise LexApiError(404, f"the docs sandbox has no model {name}")
        return model, self._tab.rows[name]

    def _find(self, model: Any, pk: Any) -> dict:
        _, rows = self._rows(model)
        for row in rows:
            if str(row["id"]) == str(pk):
                return row
        raise LexApiError(404, f"no {model.__name__} {pk}")

    def list(self, model: Any, *, filters: Mapping[str, Any] | None = None, search: str | None = None,
             ordering: str | None = None, page: int = 1, per_page: int = 25,
             fields: Sequence[str] | None = None) -> Rows:
        # Refused as lex-app's own self.api.list refuses them, so a reader trying it here sees the same error.
        own = [key for key in (filters or {}) if is_control(key)]
        if own:
            raise ValueError(f"self.api.list(filters=...): {own[0]!r} is one of lex-app's own list parameters, not a "
                             f"filter; the page, the page size and the order are page=, per_page= and ordering=")
        page, per_page = int(page), int(per_page)
        if page < 1 or per_page < 1:
            raise ValueError(f"list(page={page}, per_page={per_page}): the page and the page size are 1 or more")
        model, rows = self._rows(model)
        found = [r for r in rows if all(_matches(r, k, v) for k, v in (filters or {}).items())]
        if search:
            if not model.search_field:
                raise ValueError(f"{model.__name__} has no text field to search")
            found = [r for r in found if _matches(r, f"{model.search_field}__icontains", search)]
        for key in reversed([k for k in (ordering or "").split(",") if k]):
            name = key.lstrip("-")
            found.sort(key=lambda r: (r.get(name) is None, r.get(name)), reverse=key.startswith("-"))
        start = (page - 1) * per_page
        # The record's key always comes back, named in fields= or not, as lex-app's own self.api.list does.
        out = Rows({k: v for k, v in r.items() if fields is None or k in fields or k in record_keys(model)}
                   for r in found[start:start + per_page])
        out.count = len(found)
        return out

    #: lex.ui's own ``self.api.all``: page after page through ``list`` above, at most 10,000 rows.
    all = Api.all

    def get(self, model: Any, pk: Any) -> dict:
        return dict(self._find(model, pk))

    def create(self, model: Any, data: Mapping[str, Any]) -> dict:
        model, rows = self._rows(model)
        row = {name: None for name in model.fields}
        row.update({k: v for k, v in data.items() if k in model.fields and k != "id"})
        row["id"] = max((r["id"] for r in rows), default=0) + 1
        rows.append(row)
        return dict(row)

    def update(self, model: Any, pk: Any, data: Mapping[str, Any]) -> dict:
        row = self._find(model, pk)
        row.update({k: v for k, v in data.items() if k in model.fields and k != "id"})
        return dict(row)

    def file(self, model: Any, pk: Any, field: str) -> dict:
        """A record's file, as lex-app's API gives it: ``{"data": bytes}``. The sandbox's funds keep a report each."""
        row = self._find(model, pk)
        if model.__name__ != "Fund" or field != "report":
            raise LexApiError(404, f"{model.__name__} {pk} has no file {field!r}")
        return {"data": f"Report of {row['name']} ({row['vintage']}).\n".encode()}

    def delete(self, model: Any, pk: Any) -> None:
        _, rows = self._rows(model)
        rows.remove(self._find(model, pk))
