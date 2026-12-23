"""Which fields a list request may filter, order or group by (LEX_SEC_FILTERS).

Filtering on a field reveals its value even when the field is never returned:
``?salary__gte=100000`` answers "who earns that much" one request at a time.
A list request may only use fields a client can already see:

* fields of any serializer registered for the model (what the API returns),
* the ``limit_choices_to`` keys of foreign keys pointing at the model (the
  frontend's pickers filter by them),
* fields listed in the model's ``lex_filterable_fields``,

minus credential-shaped names (the serializer denylist) and minus fields the
caller's ``permission_read`` withholds model-wide. The primary key is always
allowed. Names that are not fields (``id_field``, AG Grid's
``ag-Grid-AutoColumn``) are ignored as before, never refused. ``lex_filterable_fields =
"__all__"`` lifts this list for a model. Framework models (audit log,
calculation log, history tables) have no such list: the frontend filters them
by internal fields.

A field must also be readable on EVERY record of the model that the caller may
read. ``permission_read`` or ``can_read`` may hide it on some records only, and
a filter, an order, a group or a total is worked out over all of them, so its
answer would depend on the values that are hidden. :func:`check_records`
refuses such a field, history tables and ``"__all__"`` included. The records
are judged as a whole, before any condition of the request, so that a refusal
says nothing about the rows a condition matches. A model reached through a
relation must be readable whole: its records are not seen one by one.
"""
from __future__ import annotations

import dataclasses
import logging
from typing import Any, Iterator, Optional, Set, Tuple

from django.core.exceptions import FieldDoesNotExist
from django.db.models import F
from django.db.models.expressions import OrderBy
from django.db.models.manager import BaseManager

from rest_framework import status
from rest_framework.exceptions import APIException

from lex.api.utils.field_sources import field_behind, source_of
from lex.core.security_flags import strict

logger = logging.getLogger(__name__)

EXEMPT_MODEL_NAMES = frozenset({"auditlog", "auditlogstatus", "calculationlog"})


class FilterNotAllowed(APIException):
    status_code = status.HTTP_400_BAD_REQUEST
    default_code = "FILTER_NOT_ALLOWED"

    def __init__(self, field_path: str):
        message = f"Filtering or ordering by '{field_path}' is not allowed."
        super().__init__({"code": "FILTER_NOT_ALLOWED", "detail": message, "error": message})


def _is_exempt(model_class) -> bool:
    name = model_class._meta.model_name
    return (
        name in EXEMPT_MODEL_NAMES
        or name.startswith("historical")
        or name.startswith("metahistorical")
        or getattr(model_class, "lex_filterable_fields", None) == "__all__"
    )


def _container(model_class):
    try:
        from lex.process_admin.settings import processAdminSite

        collection = processAdminSite.model_collection
        if collection is None:
            return None
        return collection.get_container(model_class._meta.model_name)
    except Exception:
        return None


def exposed_names(model_class) -> Set[str]:
    """Every field the serializers registered for the model give out, by the model's name for it."""
    container = _container(model_class)
    if container is None:
        return set()
    names: Set[str] = set()
    for serializer_class in _serializers(container):
        try:
            for name, field in serializer_class().fields.items():
                source = source_of(name, field)
                names.add(source and field_behind(model_class, source) or name)
        except Exception:
            continue
    return names


def _limit_choices_keys(model_class) -> Set[str]:
    keys: Set[str] = set()
    for related in model_class._meta.related_objects:
        remote = getattr(related, "field", None)
        limit = getattr(getattr(remote, "remote_field", None), "limit_choices_to", None) if remote else None
        if isinstance(limit, dict):
            keys.update(key.split("__")[0] for key in limit)
    return keys


def _model_wide_read_exclusions(model_class, request) -> Set[str]:
    """Fields permission_read withholds even when it admits the row (judged on a blank record)."""
    if not hasattr(model_class, "permission_read"):
        return set()
    from lex.core.models.LexModel import UserContext

    try:
        blank = model_class()
        result = blank.permission_read(UserContext.from_request(request, blank))
    except Exception:
        return set()
    if not getattr(result, "allowed", False):
        return set()  # a row-level rule; it says nothing about fields
    all_fields = {f.name for f in model_class._meta.fields}
    return all_fields - set(result.get_fields(all_fields))


def _cache(request) -> dict:
    holder = getattr(request, "_request", request)
    cache = getattr(holder, "_lex_filter_policy", None)
    if cache is None:
        cache = {}
        try:
            holder._lex_filter_policy = cache
        except AttributeError:  # pragma: no cover
            pass
    return cache


def _exposed_fields(model_class) -> Set[str]:
    """The fields a client can see at all, whoever asks."""
    from lex.api.serializers.sensitive_fields import is_sensitive_field_name

    model_fields = {f.name for f in model_class._meta.get_fields()}
    allowed = (exposed_names(model_class) | _limit_choices_keys(model_class)) & model_fields
    extra = getattr(model_class, "lex_filterable_fields", None) or ()
    allowed |= set(extra) & model_fields
    return {name for name in allowed if not is_sensitive_field_name(name)}


def _serializers(container) -> list:
    """The serializers the API answers with for a container's model."""
    from lex.api.serializers.base_serializers import get_serializer_map_for_model

    if hasattr(container, "get_serializers_map"):
        return list((container.get_serializers_map() or {}).values())
    return list(get_serializer_map_for_model(container.model_class).values())


def searchable_fields(container, request) -> list:
    """The columns of ``container``'s model a search over all records may look at for this caller.

    Only those a serializer gives out exactly as stored, without credentials and links, and that the caller may
    filter by. A caller judges each match by the fields the record shows (``readable_field_names``), and picks the
    column types it can search.
    """
    from lex.api.serializers.sensitive_fields import is_sensitive_field_name
    from lex.api.utils.filterable_fields import _renders_value_as_stored, renders_rows_as_stored

    model_class, given = container.model_class, set()
    for serializer_class in _serializers(container):
        if renders_rows_as_stored(serializer_class):
            try:
                fields = serializer_class().fields
            except Exception:
                continue  # it needs a request, or names a field that is missing
            given |= {
                name for name, field in fields.items()
                if not getattr(field, "write_only", False) and field.source == name and _renders_value_as_stored(field)
            }
    # Left out entry by entry, by the rule of the record each entry names:
    given.discard({"auditlog": "payload", "auditlogstatus": "error_traceback"}.get(model_class._meta.model_name))
    return [
        field for field in model_class._meta.concrete_fields
        if field.name in given and not field.is_relation and not is_sensitive_field_name(field.name)
        and path_allowed(model_class, field.name, request)
    ]


def allowed_fields(model_class, request) -> Optional[Set[str]]:
    """Top-level field names ``model_class`` may be filtered by, or ``None`` for "any"."""
    if not strict("FILTERS") or _is_exempt(model_class):
        return None
    cache = _cache(request)
    if model_class in cache:
        return cache[model_class]

    allowed = _exposed_fields(model_class) - _model_wide_read_exclusions(model_class, request)
    # The primary key is in every response (``id``/``id_field``) and the
    # bundled frontend always appends ``ordering=<pk>``: never refuse it.
    allowed.add(model_class._meta.pk.name)
    cache[model_class] = allowed
    return allowed


def path_allowed(model_class, field_path: str, request) -> bool:
    """Whether every segment of ``field_path`` (``a__b__c``) is filterable on its model."""
    current = model_class
    parts = [part for part in field_path.split("__") if part]
    field = None
    for index, part in enumerate(parts):
        allowed = allowed_fields(current, request)
        previous, field = field, _field_of(current, part)
        if field is None:
            # A lookup on the key before it (``item__isnull``) reads that key. Any other name the API doesn't give
            # out, such as a value a manager works out from other fields.
            return allowed is None or previous is not None and previous.get_lookup(part) is not None
        if allowed is not None and field.name not in allowed:
            return False
        if index < len(parts) - 1:
            related = getattr(field, "related_model", None)
            if not getattr(field, "is_relation", False) or related is None:
                return True  # the rest is a lookup on a plain field
            if allowed is not None and _container(related) is None:
                return False  # no API exposes that model; nothing of it is visible
            current = related
    return True


def _field_of(model_class, name: str):
    """The field ``name`` stands for, ``pk`` included; ``None`` when it is none of the model's."""
    try:
        return model_class._meta.pk if name == "pk" else model_class._meta.get_field(name)
    except FieldDoesNotExist:
        return None


def spelled_out(model_class, field_path: str) -> str:
    """``field_path`` with the name of the key wherever it says ``pk``."""
    current, names = model_class, []
    for part in field_path.split("__"):
        field = _field_of(current, part) if current is not None else None
        names.append(field.name if field is not None and part == "pk" else part)
        current = getattr(field, "related_model", None)
    return "__".join(names)


def check_path(model_class, field_path: str, request) -> None:
    """Refuse a field the caller may not filter, order or group by, on any or on some records."""
    if not path_allowed(model_class, field_path, request):
        raise FilterNotAllowed(field_path)
    check_records(model_class, field_path, request)


# -- fields that are hidden on some records ----------------------------------------------------------------


@dataclasses.dataclass
class _Survey:
    """What the caller may see of a model's records, all of them."""

    unreadable: list = dataclasses.field(default_factory=list)
    #: Records the grants leave out in the database, so ``unreadable`` does not list them.
    limited: bool = False
    #: Fields hidden on at least one readable record, and shown on at least one.
    hidden: set = dataclasses.field(default_factory=set)
    shown: set = dataclasses.field(default_factory=set)


def _tracked_model(model_class):
    """The model whose rule decides: the tracked one for a history table."""
    from lex.api.serializers.base_serializers import _resolve_history_source_model

    return _resolve_history_source_model(model_class) or model_class


def judged_by_record(model_class) -> bool:
    """Whether the model has a rule of its own, which may answer differently for each record."""
    from lex.api.views.model_entries.FilterValues import uses_default_read_permission

    return model_class._meta.model_name not in EXEMPT_MODEL_NAMES and not uses_default_read_permission(model_class)


def hidden_fields(serializer, instance, request) -> Set[str]:
    """The fields the API leaves out of ``instance`` for this caller."""
    fields = set(serializer._get_cached_field_names(_tracked_model(type(instance))))
    return fields - set(serializer.readable_field_names(instance, request))


def _survey(model_class, request, every: bool = False) -> _Survey:
    """Judge every record of ``model_class`` once per request. ``every``: also those its manager leaves out."""
    manager = getattr(model_class, "objects", model_class._default_manager)
    # A plain manager leaves nothing out: both ways to ask are one, and the records are judged once.
    every = every and type(manager).get_queryset is not BaseManager.get_queryset
    cache, key = _cache(request), ("records", model_class, every)
    if key not in cache:
        manager = model_class._base_manager if every else manager
        cache[key] = _judge(manager.all(), request)
    return cache[key]


def readable_rows(queryset, request):
    """``queryset`` without the rows the caller may not read, and the fields that some, and that no row shows.

    For an export, which writes the rows itself. A model without a rule of its own is not read here.
    """
    from lex.api.views.model_entries.filter_backends import UserReadRestrictionFilterBackend, apply_read_restriction

    if queryset.model._meta.model_name in EXEMPT_MODEL_NAMES or not judged_by_record(queryset.model):
        return apply_read_restriction(queryset, request), frozenset(), frozenset()
    survey = _cache(request).get(("records", queryset.model, False)) or _judge(queryset, request)
    if survey.limited:
        backend = UserReadRestrictionFilterBackend()
        queryset = backend._apply_default_permission_read_filter(
            request, queryset, *backend._get_default_permission_target(queryset.model),
        )
    if survey.unreadable:
        queryset = queryset.exclude(pk__in=survey.unreadable)
    return queryset, frozenset(survey.hidden), frozenset(survey.hidden - survey.shown)


def _judge(queryset, request) -> _Survey:
    from django.db.models import ForeignKey

    from lex.api.security import is_auth_outage
    from lex.api.serializers.base_serializers import LexSerializer
    from lex.api.views.model_entries.filter_backends import UserReadRestrictionFilterBackend

    model_class = queryset.model
    backend, serializer, survey = UserReadRestrictionFilterBackend(), LexSerializer(), _Survey()
    # The list's own queryset, so that a rule that follows a foreign key costs no query per record.
    foreign_keys = [f.name for f in model_class._meta.fields if isinstance(f, ForeignKey)]
    queryset = queryset.select_related(*foreign_keys) if foreign_keys else queryset
    target, lookup = backend._get_default_permission_target(model_class)
    if target is not None:
        survey.limited = backend.readable_ids(request, target) is not None
        queryset = backend._apply_default_permission_read_filter(request, queryset, target, lookup)

    for keys in backend.hidden_children(request, model_class):
        lookup = f"{backend._record_key(model_class)}__in"
        survey.unreadable += queryset.filter(**{lookup: keys}).values_list("pk", flat=True)
        queryset = queryset.exclude(**{lookup: keys})
    fields = set(serializer._get_cached_field_names(_tracked_model(model_class)))
    for instance, readable in backend.judged_rows(request, queryset):
        if not readable:
            survey.unreadable.append(instance.pk)
            if readable is None:
                survey.hidden |= fields  # the rule raised: nothing is known about this record
            continue
        try:
            hidden = hidden_fields(serializer, instance, request)
        except Exception as exc:
            if is_auth_outage(exc) or strict("FAIL_CLOSED"):
                raise
            hidden = set()  # legacy (LEX_SEC_FAIL_CLOSED=false): a rule that raises hides nothing
        if hidden == fields:
            survey.unreadable.append(instance.pk)  # it shows nothing, so it is no record of the caller's
            continue
        if not hidden <= survey.hidden:
            survey.hidden |= hidden
        if len(survey.shown) < len(fields):
            survey.shown |= fields - hidden
    return survey


def known_unreadable(model_class, request) -> Optional[list]:
    """The keys the caller may not read, when this request has judged every record already; else ``None``."""
    survey = _cache(request).get(("records", model_class, False))
    return None if survey is None else survey.unreadable


def readable_keys(model_class, request) -> Optional[list]:
    """Under the default rule: the keys the grants name, or ``None`` when they cover the whole model.

    ``None`` for whoever sees the names of all these records too (``names_any_record``).
    """
    from lex.api.security import names_any_record
    from lex.api.views.model_entries.filter_backends import UserReadRestrictionFilterBackend

    if names_any_record(request, model_class):
        return None
    backend = UserReadRestrictionFilterBackend()
    target, _ = backend._get_default_permission_target(model_class)
    return None if target is None else backend.readable_ids(request, target)


def hides_children(model_class, request) -> bool:
    """Whether a record of ``model_class`` is one of an inheriting model that the caller may not read."""
    from lex.api.views.model_entries.filter_backends import UserReadRestrictionFilterBackend

    cache, key = _cache(request), ("children", model_class)
    if key not in cache:
        cache[key] = any(keys.exists() for keys in UserReadRestrictionFilterBackend().hidden_children(request, model_class))
    return cache[key]


def is_forward_key(field) -> bool:
    return bool(field is not None and field.concrete and (field.many_to_one or field.one_to_one))


def path_steps(model_class, field_path: str) -> Iterator[Tuple[Any, Any, bool]]:
    """``(model, field, own)`` for every field a path reads. ``own``: it is a field of the listed record itself."""
    current, own = model_class, True
    parts = [part for part in field_path.split("__") if part]
    for index, part in enumerate(parts):
        field = _field_of(current, part)
        if field is None:
            return  # a lookup suffix or a JSON key, judged by its field
        yield current, field, own
        related = getattr(field, "related_model", None)
        if not getattr(field, "is_relation", False) or related is None:
            return
        if is_forward_key(field):
            following, key = parts[index + 1] if index + 1 < len(parts) else None, field.target_field
            if following is None:
                return
            if not key.is_relation and (following == key.name or following == "pk" and key.primary_key):
                return  # the related key, which is the foreign key's own value
        elif not field.concrete:
            yield related, field.remote_field, False  # followed backwards: the other model's foreign key is read
        current, own = related, False


def _is_key(model_class, field) -> bool:
    return bool(getattr(field, "primary_key", False)) or field.name == _tracked_model(model_class)._meta.pk.name


def _hidden_on_records(model_class, field, own: bool, request, varying: bool) -> bool:
    if (model_class._meta.model_name, field.name) in (("auditlog", "payload"), ("auditlogstatus", "error_traceback")):
        return True  # its values are left out entry by entry, by the rule of the record each entry names
    if model_class._meta.model_name in EXEMPT_MODEL_NAMES:
        return False
    if not own:
        from lex.api.security import list_denied

        if list_denied(request, model_class):
            return True
        if not judged_by_record(model_class):
            return readable_keys(model_class, request) is not None or hides_children(model_class, request)
        survey = _survey(model_class, request, every=True)
        if survey.unreadable or survey.limited:
            return True
    elif _is_key(model_class, field) or not judged_by_record(model_class):
        return False
    elif field.name not in {f.name for f in _tracked_model(model_class)._meta.get_fields()}:
        return False  # a history table's own column, which every row shows
    else:
        survey = _survey(model_class, request)
    if _is_key(model_class, field) or field.name not in survey.hidden:
        return False
    return not varying or field.name in survey.shown


def _versions_model(model_class, request):
    """The table an ``as_of`` request lists instead of ``model_class``, or ``None``."""
    from lex.api.utils.temporal import parse_as_of_datetime

    raw = getattr(request, "query_params", {}).get("as_of")
    if not raw or not parse_as_of_datetime(raw):
        return None
    history = getattr(model_class, "meta_history" if hasattr(model_class, "history_id") else "history", None)
    return getattr(history, "model", None)


def check_records(model_class, field_path: str, request, varying: bool = False) -> None:
    """Refuse ``field_path`` unless every field it reads is readable on every record the caller may read.

    ``varying``: only refuse what other records do show, for a caller that ignores a field hidden everywhere.
    """
    if not strict("FILTERS"):
        return
    steps = list(path_steps(model_class, field_path))
    versions = _versions_model(model_class, request)
    if versions is not None and steps:
        steps.append((versions, steps[0][1], True))
    for current, field, own in steps:
        if _hidden_on_records(current, field, own, request, varying):
            raise FilterNotAllowed(field_path)


#: How the Audit Log tab of a record's page asks for that record's entries. An entry always shows this key to whoever
#: may read the entry, and the others are left out of the answer whatever the filter.
_ENTRY_KEY_LOOKUPS = frozenset({"payload__id", "payload__id__exact", "payload__id__in"})


def _as_sent(value) -> tuple:
    """How a form sends ``value`` of a ``limit_choices_to`` in the address: as JSON, a list as several values."""
    sent = []
    for one in value if isinstance(value, (list, tuple)) else [value]:
        text = {True: "true", False: "false", None: ""}[one] if one is None or isinstance(one, bool) else str(one)
        sent.append(text[:-2] if isinstance(one, float) and text.endswith(".0") else text)
    return tuple(sent)


def declared_choices(model_class, query_params) -> Set[str]:
    """The filters of a request that are the whole ``limit_choices_to`` of a foreign key to ``model_class``.

    A form asks for the choices of such a field with the condition its model declares, and is told nothing but which
    records meet it. A part of the condition, or another value, is a filter like any other. So is a condition that is
    a function or a ``Q``: no form gets to know it.
    """
    found: Set[str] = set()
    for relation in model_class._meta.get_fields(include_hidden=True):
        declared = getattr(getattr(relation, "field", None), "remote_field", None) if relation.auto_created else None
        condition = getattr(declared, "limit_choices_to", None)
        if not isinstance(condition, dict) or relation.many_to_many:
            continue
        if all(tuple(query_params.getlist(key)) == _as_sent(value) for key, value in condition.items()):
            found |= set(condition)
    return found


def check_filter(model_class, field_path: str, lookup_path: str, request, negated: bool = False) -> None:
    """:func:`check_path` for a filter that compares ``lookup_path``."""
    by_record = model_class._meta.model_name == "auditlog" and lookup_path in _ENTRY_KEY_LOOKUPS and not negated
    if not by_record:
        check_path(model_class, field_path, request)


def check_order(model_class, field_path: str, request) -> None:
    """:func:`check_records` for an order, which for a foreign key follows the related model's own ordering."""
    check_records(model_class, field_path, request)
    if not strict("FILTERS"):
        return
    current, field = model_class, None
    parts = field_path.split("__")
    for part in parts:
        try:
            field = current._meta.get_field(part)
        except Exception:
            return
        current = getattr(field, "related_model", None) or current
    if not getattr(field, "is_relation", False) or parts[-1] == getattr(field, "attname", None):
        return
    for name in _ordering_names(current):
        if name is None:
            if judged_by_record(current):
                raise FilterNotAllowed(field_path)
        elif name != "pk":
            check_order(model_class, f"{field_path}__{name}", request)


def _ordering_names(model_class) -> list:
    """The field paths of ``Meta.ordering``; ``None`` for an expression that is not a plain field."""
    names = []
    for key in model_class._meta.ordering or ():
        if isinstance(key, OrderBy):
            key = key.expression
        if isinstance(key, F):
            key = key.name
        names.append(key.lstrip("-") if isinstance(key, str) else None)
    return names


def safe_default_order(queryset, request):
    """``queryset`` ordered by its key instead of ``Meta.ordering`` when that reads a field hidden on some records.

    Nobody asked for this order, so it is replaced, not refused.
    """
    query, model_class = queryset.query, queryset.model
    if query.order_by or not query.default_ordering or not strict("FILTERS"):
        return queryset
    for name in _ordering_names(model_class):
        try:
            if name is None and judged_by_record(model_class):
                raise FilterNotAllowed("ordering")
            if name is not None and name != "pk":
                check_order(model_class, name, request)
        except FilterNotAllowed:
            return queryset.order_by("pk")
    return queryset
