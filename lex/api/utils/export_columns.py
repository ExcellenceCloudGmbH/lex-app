"""The export columns that are no database column: which names count as one, and how a cell is read.

A column never calls a method just because its name was sent. It may name

* a field, a property or a cached property of the model,
* what a serializer of the model gives out, and what the model's manager adds to its records,
* ``short_description``, the record's name,
* a method that the model names in ``lex_export_methods``, or that a serializer of the model reads,

and a dotted path of these, each step by the same rule. A name that lex-app's or Django's own models have is never
called, also when the project overrides it.
"""

from __future__ import annotations

import functools
import inspect
import logging
from typing import Any, Callable, List, Optional, Set, Tuple

from django.core.exceptions import FieldDoesNotExist
from django.db.models import Manager, Model, QuerySet
from django.utils.functional import cached_property as django_cached_property

from lex.api.utils.field_sources import field_behind

logger = logging.getLogger(__name__)

FIELD, VALUE, METHOD, TEXT = "field", "value", "method", "text"
_PROPERTIES = (property, functools.cached_property, django_cached_property)
_FRAMEWORK = ("django.", "django_lifecycle", "lex.core.")


@functools.lru_cache(maxsize=1)
def _framework_names() -> frozenset:
    from lex.core.models.CalculationModel import CalculationModel
    from lex.core.models.LexModel import LexModel

    return frozenset(dir(Model)) | frozenset(dir(LexModel)) | frozenset(dir(CalculationModel))


def given_out(model) -> Tuple[Set[str], Set[str], Set[str]]:
    """What the model's serializers give out: every name, those they read from the record under that name, and those
    whose value no other field stands behind (:mod:`lex.api.utils.field_sources`)."""
    from rest_framework.serializers import SerializerMethodField

    from lex.api.filter_policy import _container, _serializers

    names, read, own, container = set(), set(), set(), _container(model)
    for serializer_class in _serializers(container) if container is not None else ():
        try:
            fields = serializer_class().fields.items()
        except Exception:
            continue
        for name, field in fields:
            if not field.write_only:
                names.add(name)
                if field.source in (name, "*") or field_behind(model, field.source) is None:
                    own.add(name)
                if field.source == name and not isinstance(field, SerializerMethodField):
                    read.add(name)
    return names, read, own


def _added(model) -> Set[str]:
    """What the model's manager adds to every record."""
    try:
        return set(model._default_manager.all().query.annotations)
    except Exception:
        return set()


class ExportColumns:
    """Reads the columns of one export. ``shown(record, own)`` says which fields of a record the export may hold.

    It answers ``None`` when the record hides nothing. ``own``: it is a record of the exported table itself, not one
    reached from there. ``value_of(record, name)`` reads a value from a record.
    """

    def __init__(self, shown: Callable[[Model, bool], Optional[Set[str]]], value_of: Callable[[Model, str], Any]):
        self._shown = shown
        self._value_of = value_of
        self._names: dict = {}

    def relations(self, model, path: str) -> Optional[List[str]]:
        """The foreign keys ``path`` follows first, or ``None`` when it is no column."""
        followed, parts = [], path.split(".")
        for index, part in enumerate(parts):
            kind = self._kind(model, part)
            if kind is None:
                return None
            if kind != FIELD:
                return followed  # what comes after is known with the value
            if index < len(parts) - 1:
                field = model._meta.get_field(part)
                if not field.is_relation or part != field.name:
                    return None
                model = field.related_model
                followed.append(part)
        return followed

    def read(self, record: Model, path: str) -> Any:
        """The value of ``path``; ``None`` where a record on the way hides it."""
        current, shown = record, self._shown(record, True)
        for part in path.split("."):
            if not isinstance(current, Model):
                return None
            kind = self._kind(type(current), part)
            if kind is None or not self._may_show(type(current), part, kind, shown):
                return None
            current = self._value(current, part, kind)
            if isinstance(current, Model):
                shown = self._shown(current, False)
        return self.cell(current)

    def cell(self, value: Any) -> Any:
        """``value`` as an export may write it: a record that may not be exported is its key, not its name."""
        if isinstance(value, Model):
            shown = self._shown(value, False)
            return value if shown is None or shown else value.pk
        if isinstance(value, Manager):
            return None
        if isinstance(value, QuerySet):
            value = list(value[:21])  # as many as its text would name
        if isinstance(value, (list, tuple, set, frozenset)):
            cells = [self.cell(one) for one in value]
            return value if all(new is old for new, old in zip(cells, value)) else cells
        if isinstance(value, dict):
            return {key: self.cell(one) for key, one in value.items()}
        return value

    def _names_of(self, model) -> Tuple[Set[str], Set[str], Set[str], Set[str]]:
        if model not in self._names:
            self._names[model] = (*given_out(model), _added(model))
        return self._names[model]

    def _kind(self, model, name: str) -> Optional[str]:
        if name == "short_description":
            return TEXT
        if not name or name.startswith("_"):
            return None
        try:
            field = model._meta.get_field(name)
        except FieldDoesNotExist:
            pass
        else:
            return FIELD if field.concrete and not field.many_to_many else None
        given, read, _, added = self._names_of(model)
        static = inspect.getattr_static(model, name, None)
        if isinstance(static, _PROPERTIES):
            owner = next(cls for cls in model.__mro__ if name in vars(cls))
            return VALUE if name in given or not owner.__module__.startswith(_FRAMEWORK) else None
        if static is not None:
            named = getattr(model, "lex_export_methods", None) or ()
            # A single name in brackets without a comma is text, whose parts are no names.
            named = (named,) if isinstance(named, str) else named
            # Anything else than a collection of names, such as a method or ``True``, names nothing.
            named = name in read or isinstance(named, (list, tuple, set, frozenset)) and name in named
            if inspect.isfunction(static) and named and name not in _framework_names():
                return None if getattr(static, "alters_data", False) else METHOD
            return None
        return VALUE if name in given or name in added else None

    def _may_show(self, model, name: str, kind: str, shown: Optional[Set[str]]) -> bool:
        if shown is None:
            return True
        if not shown:
            return False
        if kind == FIELD:
            return model._meta.get_field(name).name in shown
        # Another value may be worked out from any field, so the record must hide none.
        return kind == TEXT or name in self._names_of(model)[2] or {f.name for f in model._meta.fields} <= shown

    def _value(self, record: Model, name: str, kind: str) -> Any:
        try:
            value = self._value_of(record, name)
            if callable(value):
                value = value() if kind in (METHOD, TEXT) else None
        except Exception:
            logger.debug("export: %s.%s raised; the cell stays blank", type(record).__name__, name, exc_info=True)
            value = None
        return str(record) if value is None and kind == TEXT else value
