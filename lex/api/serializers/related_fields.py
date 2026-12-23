"""Serializer fields that show a related record: its text, one of its values, or the record itself.

``StringRelatedField``, ``SlugRelatedField``, a nested serializer and ``depth`` give out what ``source="boss.name"``
does, so the related record's own rule holds for them too (``LEX_SEC_NOT_FOUND``). A record the caller may not read

* is its key where the text of the record would be, as the plain foreign key gives it,
* is ``None`` where a value or a nested record would be,
* is missing from a list of nested records or of values.

A field that also takes values is left out instead: a form that sends back what it got would remove the link. But where
the project's own code writes the field, it is shown like one that only reads, as that code might take a missing field for
an empty one; what is sent for it is refused if something of it is hidden (:func:`hides`).
A field or a serializer with a ``to_representation`` of its own is the project's code. Of a nested one, that holds for
a record the caller may read.
"""

from __future__ import annotations

import functools

from django.db.models import ForeignKey, Manager, Model, QuerySet
from rest_framework import serializers
from rest_framework.relations import ManyRelatedField

from lex.api.utils.field_sources import field_behind, source_of


class LeftOut(serializers.SkipField):
    """The field is left out of the answer because of what the caller may read."""


def left_out(field, record) -> bool:
    """Whether the answer about ``record`` leaves out ``field``, one that also takes values, by the related record's rule."""
    if not isinstance(field, (serializers.RelatedField, ManyRelatedField, serializers.BaseSerializer)):
        return False
    try:
        field.get_attribute(record)
    except LeftOut:
        return True
    except Exception:
        return False  # there is no such record
    return False


def hides(field, record) -> bool:
    """Whether the caller is not shown a record that ``field`` leads to, or a value of one that ``field`` writes."""
    asked = getattr(field, "_lex_hides", None)
    return asked is not None and asked(record)


def own_code_writes(field) -> bool:
    """Whether a serializer around ``field`` has an ``update`` or ``save`` of the project's own, which may write it."""
    around = field.parent
    while around is not None:
        for step in type(around).__mro__:
            if not step.__module__.startswith(("rest_framework.", "lex.api.")) and {"update", "save"} & set(vars(step)):
                return True
        around = around.parent
    return False


def written_by_project(field) -> bool:
    """Whether only code of the project's own can write ``field``: any nested one, which Django REST framework refuses to
    write itself, and every field below an ``update`` or ``save`` of its own."""
    return isinstance(field, serializers.BaseSerializer) or own_code_writes(field)


def judge_related(owner, serializer, fields) -> None:
    """Make the bound ``fields`` of ``serializer`` ask ``owner``, the ``LexSerializer`` that answers, before they show."""
    model = getattr(getattr(serializer, "Meta", None), "model", None)
    for field in fields.values():
        if field.write_only:
            continue
        relation = field.child_relation if isinstance(field, ManyRelatedField) else field
        if isinstance(relation, (serializers.StringRelatedField, serializers.SlugRelatedField)):
            if not getattr(type(relation).to_representation, "__module__", "").startswith("rest_framework."):
                continue
            if isinstance(relation, serializers.StringRelatedField):
                _judge_text(owner, relation, _target(model, field.source))
            else:
                _judge_records(owner, field, relation.slug_field.replace("__", "."))
        elif isinstance(field, serializers.ListSerializer) and isinstance(field.child, serializers.Serializer):
            _judge_fields(owner, field.child)
            _judge_records(owner, field)
        elif isinstance(field, serializers.Serializer):
            _judge_fields(owner, field)
            _judge_records(owner, field)


def _target(model, source: str) -> str:
    """The attribute of the related record whose value the foreign key itself holds."""
    behind = field_behind(model, source) if model is not None and "." not in source else None
    link = model._meta.get_field(behind) if behind else None
    return link.target_field.attname if isinstance(link, ForeignKey) else "pk"


def _judge_text(owner, field, target: str) -> None:
    given = field.to_representation

    def to_representation(record):
        if not isinstance(record, Model) or owner.shown_from(owner.context.get("request"), record, "__str__"):
            return given(record)
        return getattr(record, target, record.pk)

    field.to_representation = to_representation


def _judge_records(owner, field, path: str | None = None) -> None:
    """Let ``field`` reach only records whose ``path`` the caller may read; without one, readable records."""
    given = field.get_attribute
    nested = field.child if isinstance(field, serializers.ListSerializer) else field

    def hides_value(record) -> bool:
        request = owner.context.get("request")
        fields = owner.fields_of_related(request, record)
        if fields is None:
            return False
        getattr(nested, "_lex_judge_fields", lambda: None)()
        return any(
            not owner.source_shown(record, source_of(name, one) or name, fields, request) or hides(one, record)
            for name, one in nested.fields.items() if not one.read_only and not one.write_only)

    def shown(record) -> bool:
        request = owner.context.get("request")
        if not isinstance(record, Model):
            return True
        if path is not None:
            return owner.shown_from(request, record, path)
        fields = owner.fields_of_related(request, record)
        return fields is None or bool(fields)

    def hidden(instance) -> bool:
        try:
            found = given(instance)
            records = found.all() if isinstance(found, Manager) else found
        except Exception:
            return False  # there is no such record
        return any(not shown(record) or path is None and isinstance(record, Model) and hides_value(record)
                   for record in (records if isinstance(records, (QuerySet, list, tuple)) else [records]))

    def get_attribute(instance):
        found = given(instance)
        if isinstance(found, Model):
            if shown(found):
                return found
            if field.read_only or written_by_project(field):
                return None
            raise LeftOut()
        if not isinstance(found, (Manager, QuerySet, list, tuple)):
            return found
        rows = found.all() if isinstance(found, Manager) else found
        seen = [record for record in rows if shown(record)]
        if len(seen) == len(rows):
            return rows
        if not field.read_only and not written_by_project(field):
            raise LeftOut()  # what is sent back would take the missing ones away
        own_list = isinstance(field, serializers.ListSerializer) and not type(
            field).to_representation.__module__.startswith("rest_framework.")
        return rows.filter(pk__in=[one.pk for one in seen]) if own_list and isinstance(rows, QuerySet) else seen

    field.get_attribute, field._lex_hides = get_attribute, hidden


def _judge_fields(owner, nested) -> None:
    """Take from what ``nested`` gives of a record the fields that this record hides."""
    from lex.api.serializers.base_serializers import LexSerializer

    if isinstance(nested, LexSerializer) or getattr(nested, "_lex_judged", False):
        return  # it judges its records itself; or it does already
    nested._lex_judged, given = True, nested.to_representation
    judge = nested.__dict__["_lex_judge_fields"] = functools.cache(lambda: judge_related(owner, nested, nested.fields))

    def to_representation(record):
        judge()  # now, not before: a serializer may be nested in itself
        found, request = given(record), owner.context.get("request")
        shown = owner.fields_of_related(request, record) if isinstance(record, Model) else None
        if shown is None or not isinstance(found, dict):
            return found
        return type(found)(
            (name, value) for name, value in found.items()
            if owner.source_shown(record, source_of(name, nested.fields.get(name)) or name, shown, request)
        )

    nested.to_representation = to_representation
