"""``lex reflex add`` -- page templates bound to a project's model, and ``lex reflex check``.

``lex reflex add <block> --model <Model>`` writes one dashboard module into the
project's ``_dashboards/`` package and imports it from ``_reflex_structure.py``,
so the page is part of the app the next time it compiles:

========================  ====================================================
``list_report``           the model's records in a server-paged table
``object_page``           one record's dashboard -- its title and lex-app's own
                          record page -- for the model's ``reflex_main``
``overview``              KPI tiles over the model, with its table
========================  ====================================================

Every template uses lex-app's surface (``lex_page``, ``lex_table``,
``lex_view``) and ``lex.ui`` (``ui.State``, ``@ui.load``), so what it writes
is signed-in, in lex-app's chrome, and reads its data through lex-app's API as
the user. The folder starts with ``_`` so Django's model discovery never
imports a dashboard -- and with it Reflex -- into the Django process.

``lex reflex check`` runs RFDS's ``lint --strict`` over the project's
dashboards and ``doctor`` over the project, as CI does.

Nothing here imports Reflex or Django: ``lex reflex`` runs without either.
"""

from __future__ import annotations

import re
import string
from pathlib import Path

#: Where ``lex reflex add`` writes: a package Django's discovery skips (``_``).
DASHBOARDS_DIR = "_dashboards"

BLOCKS = ("list_report", "object_page", "overview")

_HEADER = '''"""${title_doc} -- written by `lex reflex add ${block} --model ${model}`; yours to change.

${loaded_by}
"""

'''

_LIST_REPORT = _HEADER + '''import rfds
from django.apps import apps

from lex.lex_app.reflex import lex_page, lex_table
from lex.lex_app.settings import repo_name

ROUTE = ${route_lit}


def _model():
    return apps.get_model(repo_name, "${model}")


@lex_page(ROUTE, title=${title_lit}, nav=${nav_lit}, requires=f"{repo_name}.${model}:read")
def ${func}():
    """Every ${model} the user may see, paged, sorted and filtered on the server."""
    return rfds.page(
        rfds.page_header(title=${title_lit}, path=ROUTE),
        lex_table(_model()),
    )
'''

_OBJECT_PAGE = _HEADER + '''import reflex as rx
import rfds
import rfds.types
from django.apps import apps

from lex import ui
from lex.lex_app.reflex import lex_view
from lex.lex_app.settings import repo_name


def _model():
    return apps.get_model(repo_name, "${model}")


class ${state}(ui.State):
    """The ${model} the URL names, read through lex-app's API as the user."""

    pk: str = ""
    record: dict[str, rfds.types.WireValue] = {}

    # Started on mount by the page below: a failure shows in place, through ui.failed.
    @ui.load
    def open(self):
        self.pk = str(self.params.get("pk") or "")
        if not self.pk:
            raise ui.Refuse("This link does not name a ${model}.")
        # A record the user may not see, or that is gone, shows itself as a message in place.
        self.record = self.api.get(_model(), self.pk)


def ${func}() -> rx.Component:
    """The record dashboard. Return it from the model's hook::

        @classmethod
        def reflex_main(cls):
            from ${package}._dashboards.${module} import ${func}
            return ${func}()
    """
    problem = ui.failed(${state}.open)
    return rfds.page(
        rfds.page_header(title="${model} " + ${state}.pk, path="/${model_lower}"),
        rx.cond(
            problem != "",
            rfds.inline_message(problem, tone="warning"),
            rx.cond(
                ${state}.record,
                # lex-app's own record page: its fields, actions and history, as the user may see them.
                lex_view(f"${model_lower}/{${state}.pk}/show", height=600),
                rfds.spinner(label="Loading"),
            ),
        ),
        on_mount=${state}.open,
    )
'''

_OVERVIEW = _HEADER + '''import rfds
from django.apps import apps

from lex import ui
from lex.lex_app.reflex import lex_page, lex_table
from lex.lex_app.settings import repo_name

ROUTE = ${route_lit}


def _model():
    return apps.get_model(repo_name, "${model}")


class ${state}(ui.State):
    """The overview's figures, computed in the database."""

    total: int = 0

    # Counting rows reads the database directly, so the load says what it requires.
    @ui.load(requires=ui.permission(f"{repo_name}.${model}", "read"))
    def open(self):
        self.total = _model()._default_manager.count()


@lex_page(ROUTE, title=${title_lit}, nav=${nav_lit}, requires=f"{repo_name}.${model}:read",
          on_load=${state}.open)
def ${func}():
    """KPIs over ${model}, then its records."""
    return rfds.page(
        rfds.page_header(title=${title_lit}, path=ROUTE),
        rfds.grid(
            rfds.kpi_tile(label="${model} records", value=${state}.total, kind="count"),
            columns=3,
        ),
        lex_table(_model()),
    )
'''

_TEMPLATES = {"list_report": _LIST_REPORT, "object_page": _OBJECT_PAGE, "overview": _OVERVIEW}

_IMPORT_LINE = "from .{package} import {module}  # noqa: F401  (registers its page)\n"


#: What ``--route`` may be: an address of the app, the characters a Reflex route takes.
_ROUTE = re.compile(r"/[\w\-/\[\]]*")


def _literal(text: str) -> str:
    """``text`` as a double-quoted Python string literal: every quote, backslash and line break escaped (JSON's
    escapes are Python's too)."""
    import json

    return json.dumps(text, ensure_ascii=False)


def _one_line(text: str) -> str:
    """``text`` for the module's docstring: one line, no quote or backslash that would end or escape it."""
    return " ".join(text.replace("\\", "/").replace('"', "'").split())


def snake(name: str) -> str:
    """``CashPosition`` -> ``cash_position``."""
    return re.sub(r"(?<!^)(?=[A-Z])", "_", name).lower()


def render(block: str, model: str, *, route: str | None = None, title: str | None = None,
           nav: str = "Dashboards", package: str = "your_repo") -> tuple[str, str]:
    """``(module name, source)`` of ``block`` for ``model``.

    ``package`` is the project's own package -- its repository folder -- which an
    import from a model module must name: a relative import from a model in a
    subfolder (``Input/Fund.py``) would resolve inside that subfolder.
    """
    if block not in _TEMPLATES:
        raise ValueError(f"unknown block {block!r}; blocks: {', '.join(BLOCKS)}")
    if not re.fullmatch(r"[A-Z][A-Za-z0-9_]*", model or ""):
        raise ValueError(f"--model is a model class name such as Fund, got {model!r}")
    base = snake(model)
    module = f"{base}_{block}"
    words = {"list_report": "list", "object_page": "record", "overview": "overview"}[block]
    title = title or f"{model} {words}"
    route = route or f"/{base.replace('_', '-')}" + ("" if block == "list_report" else f"-{words}")
    if not _ROUTE.fullmatch(route):
        raise ValueError(f"--route is an address of the app: '/' then letters, digits, '_', '-', '/' and [parameters] "
                         f"(/funds/[key]), got {route!r}")
    values = {
        "block": block, "model": model, "model_lower": model.lower(), "title_doc": _one_line(title),
        "title_lit": _literal(title), "route_lit": _literal(route), "nav_lit": _literal(nav), "func": f"{base}_{words}_page",
        "state": f"{model}{words.capitalize()}State", "module": module, "package": package,
        "loaded_by": ("A record dashboard: the model's reflex_main imports and returns it (see below)."
                      if block == "object_page" else
                      "Imported by _reflex_structure.py, which registers its page when the app compiles."),
    }
    return module, string.Template(_TEMPLATES[block]).substitute(values)


def add_block(project_root: Path, block: str, model: str, *, route: str | None = None, title: str | None = None,
              nav: str = "Dashboards", force: bool = False, register: bool = True) -> list[Path]:
    """Write ``block`` for ``model`` into the project; returns the files written or changed."""
    package = project_root.name if project_root.name.isidentifier() else "your_repo"
    module, source = render(block, model, route=route, title=title, nav=nav, package=package)
    package = project_root / DASHBOARDS_DIR
    package.mkdir(exist_ok=True)
    touched = []
    init = package / "__init__.py"
    if not init.exists():
        init.write_text('"""The project\'s Reflex dashboards (lex reflex add)."""\n', encoding="utf-8")
        touched.append(init)
    target = package / f"{module}.py"
    if target.exists() and not force:
        raise FileExistsError(f"{target} exists; pass --force to replace it")
    target.write_text(source, encoding="utf-8")
    touched.append(target)
    if register and block != "object_page":
        structure = project_root / "_reflex_structure.py"
        line = _IMPORT_LINE.format(package=DASHBOARDS_DIR, module=module)
        existing = structure.read_text(encoding="utf-8") if structure.exists() else ""
        if line.strip() not in existing:
            if not existing:
                existing = ('"""The project\'s Reflex dashboards: main() is the home page."""\n\n'
                            "import rfds\n\n\n"
                            "def main():\n"
                            '    return rfds.page(rfds.page_header(title="Overview", path="/"))\n')
            structure.write_text(existing.rstrip("\n") + "\n\n" + line, encoding="utf-8")
            touched.append(structure)
    return touched


def check_paths(project_root: Path) -> list[str]:
    """What ``lex reflex check`` lints: the structure module, the dashboards package, and every module
    of the project they import (transitively; lex-app's, Reflex's and other packages' are not)."""
    from lex.lex_app.reflex.ui.checks import followed

    paths = []
    for name in ("_reflex_structure.py", DASHBOARDS_DIR):
        if (project_root / name).exists():
            paths.append(str(project_root / name))
    return followed(paths, project_root) if paths else paths


def run_check(project_root: Path) -> int:
    """lex.ui's findings, RFDS's ``lint --strict`` over the dashboards, then ``doctor``; 0 = clean.

    lex.ui's checks read every followed module; RFDS's lint the structure module and the dashboards, as
    always, and of the modules they import only those that draw (import Reflex, RFDS or lex.ui): its rules
    are for drawing code, and a helper module of plain logic would only be noise."""
    from rfds.cli import main as rfds_main

    from lex.lex_app.reflex.ui import checks

    paths = check_paths(project_root)
    status = 0
    if paths:
        status = checks.report(checks.find(paths)) or status
        roots = [str(project_root / name) for name in ("_reflex_structure.py", DASHBOARDS_DIR)
                 if (project_root / name).exists()]
        drawn = [*roots, *checks.drawing([one for one in paths if one not in roots])]
        if drawn:
            status = rfds_main(["lint", "--strict", *drawn]) or status
    return rfds_main(["doctor", "--app-root", str(project_root)]) or status
