"""Serializer fields that show a related record: its text, one of its values, or the record itself.

``StringRelatedField``, ``SlugRelatedField``, a nested serializer and ``depth`` give out what ``source="boss.name"``
does, so the related record's own rule holds for them too (``LEX_SEC_NOT_FOUND``). A record the caller may not read

* is its key where the text of the record would be, as the plain foreign key gives it,
* is ``None`` where a value or a nested record would be,
* is missing from a list of nested records or of values.

A field that also takes values is left out instead: a form that sends back what it got would remove the link.
A field or a serializer with a ``to_representation`` of its own is the project's code. Of a nested one, that holds for
a record the caller may read.
"""

from __future__ import annotations

from django.db.models import ForeignKey, Manager, Model, QuerySet
from rest_framework import serializers
from rest_framework.relations import ManyRelatedField

from lex.api.utils.field_sources import field_behind, source_of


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

    def shown(record) -> bool:
        request = owner.context.get("request")
        if not isinstance(record, Model):
            return True
        if path is not None:
            return owner.shown_from(request, record, path)
        fields = owner.fields_of_related(request, record)
        return fields is None or bool(fields)

    def get_attribute(instance):
        found = given(instance)
        if isinstance(found, Model):
            if shown(found):
                return found
            if field.read_only:
                return None
            raise serializers.SkipField()
        if not isinstance(found, (Manager, QuerySet, list, tuple)):
            return found
        rows = found.all() if isinstance(found, Manager) else found
        seen = [record for record in rows if shown(record)]
        if len(seen) == len(rows):
            return rows
        if not field.read_only:
            raise serializers.SkipField()  # what is sent back would take the missing ones away
        own_list = isinstance(field, serializers.ListSerializer) and not type(
            field).to_representation.__module__.startswith("rest_framework.")
        return rows.filter(pk__in=[one.pk for one in seen]) if own_list and isinstance(rows, QuerySet) else seen

    field.get_attribute = get_attribute


def _judge_fields(owner, nested) -> None:
    """Take from what ``nested`` gives of a record the fields that this record hides."""
    from lex.api.serializers.base_serializers import LexSerializer

    if isinstance(nested, LexSerializer):
        return  # it judges its records itself
    given, judged = nested.to_representation, []

    def to_representation(record):
        if not judged:  # now, not before: a serializer may be nested in itself
            judged.append(True)
            judge_related(owner, nested, nested.fields)
        found, request = given(record), owner.context.get("request")
        shown = owner.fields_of_related(request, record) if isinstance(record, Model) else None
        if shown is None or not isinstance(found, dict):
            return found
        return type(found)(
            (name, value) for name, value in found.items()
            if owner.source_shown(record, source_of(name, nested.fields.get(name)) or name, shown, request)
        )

    nested.to_representation = to_representation
