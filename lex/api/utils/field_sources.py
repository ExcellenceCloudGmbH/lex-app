"""Which model field a field of a serializer stands for.

A serializer may give a model field another name (``wage = IntegerField(source="salary")``), or give out a value of a
related record (``boss_name = CharField(source="boss.name")``). A permission rule names model fields, so every check
that starts from a serializer's field asks here first. ``source="*"``, a ``SerializerMethodField``, and a source that
is a property or method of the model are the project's own code: no model field stands behind them.
"""

from __future__ import annotations

import functools
import re
from typing import Optional

from django.core.exceptions import FieldDoesNotExist
from rest_framework import serializers


def source_of(name: str, field) -> Optional[str]:
    """The path ``field`` reads and writes when that is not simply the field ``name``."""
    source = getattr(field, "source", None)
    return None if source in (None, "*", name) else source


def related_path(name: str, field) -> str | None:
    """The path to what ``field`` shows of a related record (``boss.name``), or ``None`` when it shows none."""
    source = getattr(field, "source", None) or name
    relation = getattr(field, "child_relation", None) or field
    if isinstance(relation, serializers.StringRelatedField):
        return f"{source}.__str__"
    if isinstance(relation, serializers.SlugRelatedField):
        return f"{source}.{relation.slug_field.replace('__', '.')}"
    if isinstance(field, serializers.BaseSerializer) and source != "*":
        return f"{source}.*"
    return None


@functools.lru_cache(maxsize=4096)
def field_behind(model_class, source: str) -> Optional[str]:
    """The name of the model field that the first step of ``source`` reads, or ``None`` when it reads none."""
    first = source.split(".", 1)[0]
    meta = model_class._meta
    if first == "pk":
        return meta.pk.name
    shown_as = re.fullmatch(r"get_(\w+)_display", first)
    for name in (first, *(shown_as.groups() if shown_as else ())):
        try:
            field = meta.get_field(name)
        except FieldDoesNotExist:
            field = next((one for one in meta.concrete_fields if one.attname == name), None)
        if field is not None and (field.concrete or field.many_to_many and not field.auto_created):
            return field.name
    return None
