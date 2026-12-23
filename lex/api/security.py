"""Permission enforcement shared by lex's REST endpoints.

One place for the checks that every endpoint applies the same way:

* :func:`read_result` – ``permission_read`` for one record, evaluated at most
  once per request (the list filter, the serializer and the reserved-scopes
  field all ask; BUG-011).
* :func:`is_readable` – whether the caller may see a record at all.
* :func:`edit_denial` – the 400 answer when a write touches fields the caller
  may not edit (BUG-010), or ``None``.
* :func:`refusal` – the 400 body ``{code, detail, error}`` every refusal uses.
* :func:`guarded` – runs a permission hook; an exception denies when
  ``LEX_SEC_FAIL_CLOSED`` is on (the default) and allows as before when off --
  except an auth outage (:func:`is_auth_outage`), which is re-raised either way.
* :func:`is_auth_outage` – whether an exception means "the auth backend could
  not answer" or "the sign-in is gone" (503 / 401), which no fail-closed or
  fail-open branch may turn into a denial or a grant.
* :func:`write_denial` – the 400 answer when a non-superuser writes to a
  history table (``LEX_SEC_HISTORY_WRITE``) or to Django's users and groups
  (``LEX_SEC_INTERNAL``), or ``None``.
* :func:`list_denied` – a model's own ``permission_list`` refuses the list.
* :func:`error_detail` – an error body without its server traceback unless
  tracebacks may be shown (``LEX_SEC_TRACEBACKS``, ``LEX_API_TRACEBACKS``).

Denials never answer 403: the bundled frontend signs the user out on a 403,
so a record the caller may not read is 404 and a field it may not edit is 400.
"""
from __future__ import annotations

import functools
import logging
import re
from typing import Any, Callable, Iterable, Mapping, Optional

from django.core.exceptions import ValidationError
from django.db.models import OneToOneRel
from rest_framework import status
from rest_framework.fields import empty
from rest_framework.relations import ManyRelatedField
from rest_framework.response import Response
from rest_framework.serializers import BaseSerializer, ListSerializer

from lex.api.utils.field_sources import field_behind, related_path, source_of
from lex.core.security_flags import expose_tracebacks, is_superuser, strict

logger = logging.getLogger(__name__)

_MEMO_ATTR = "_lex_permission_memo"

#: Request keys that steer an update but are not fields of the record.
CONTROL_KEYS = frozenset({"calculate", "cancel", "is_calculated", "id"})


def _holder(request):
    return getattr(request, "_request", request)


def _memo(request) -> dict:
    holder = _holder(request)
    memo = getattr(holder, _MEMO_ATTR, None)
    if memo is None:
        memo = {}
        try:
            setattr(holder, _MEMO_ATTR, memo)
        except AttributeError:  # pragma: no cover - exotic request objects
            pass
    return memo


def _memo_key(kind: str, instance):
    # A record made from a version's values has the record's key: its decision is kept under the version's row.
    instance = getattr(instance, "_lex_version_row", instance)
    pk = getattr(instance, "pk", None)
    meta = getattr(type(instance), "_meta", None)
    label = getattr(meta, "label", None)
    if pk is None or label is None:
        return None
    try:
        hash(pk)
    except TypeError:
        return None
    return (kind, label, pk)


def remember(request, kind: str, instance, result) -> None:
    key = _memo_key(kind, instance)
    if request is None or key is None:
        return
    _memo(request)[key] = result


def recalled(request, kind: str, instance):
    key = _memo_key(kind, instance)
    if request is None or key is None:
        return None
    return _memo(request).get(key)


def is_auth_outage(exc: BaseException) -> bool:
    """Whether ``exc`` is an auth outcome, not a failed permission check.

    Keycloak or the token endpoint could not answer (503 ``auth_unavailable``), or the
    sign-in is no longer accepted (401). Both have their own answer in the HTTP auth
    contract; turning them into a denial would show a signed-in user "permission denied"
    during a Keycloak blip, and turning them into a grant would open records to whoever
    asks while Keycloak is down. Every ``except Exception`` that decides access re-raises
    these first.
    """
    from oauth2_authcodeflow.exceptions import OIDCAuthUnavailable, OIDCSessionEnded

    from lex.api.keycloak.uma_client import KeycloakUnauthorized, KeycloakUnavailable
    from lex.authentication.drf_exceptions import AuthUnavailable, SessionRejected

    return isinstance(
        exc,
        (AuthUnavailable, SessionRejected, OIDCAuthUnavailable, OIDCSessionEnded, KeycloakUnavailable, KeycloakUnauthorized),
    )


def guarded(hook: Callable[..., Any], *args, deny: Any, allow: Any, what: str):
    """Call a permission hook; on an exception deny (fail closed) or allow (legacy).

    An auth outage (:func:`is_auth_outage`) is neither: it propagates to the contract's
    401/503 answer.
    """
    try:
        return hook(*args)
    except Exception as exc:
        if is_auth_outage(exc):
            raise
        if strict("FAIL_CLOSED"):
            logger.exception("Permission check %s raised; access denied (LEX_SEC_FAIL_CLOSED).", what)
            return deny
        logger.warning("Permission check %s raised; access allowed (LEX_SEC_FAIL_CLOSED is off).", what, exc_info=True)
        return allow


def read_result(request, instance):
    """``permission_read`` for ``instance``, once per request and record."""
    from lex.core.models.LexModel import PermissionResult, UserContext

    cached = recalled(request, "read", instance)
    if cached is not None:
        return cached
    if not hasattr(instance, "permission_read"):
        result = PermissionResult.allow_all("no permission_read")
    else:
        context = UserContext.from_request(request, instance)
        result = guarded(
            instance.permission_read,
            context,
            deny=PermissionResult.deny("permission_read raised"),
            allow=PermissionResult.allow_all("permission_read raised (legacy allow)"),
            what=f"{type(instance).__name__}.permission_read",
        )
    remember(request, "read", instance, result)
    return result


def can_read_shows(request, instance) -> bool:
    """Whether a ``can_read`` that replaces LexModel's own shows anything of ``instance``.

    The serializer asks it beside ``permission_read``; a record of which it shows nothing is none of the caller's.
    """
    from lex.core.models.LexModel import LexModel

    if getattr(type(instance), "can_read", LexModel.can_read) is LexModel.can_read:
        return True
    return bool(guarded(
        instance.can_read, request, deny=None, allow=True, what=f"{type(instance).__name__}.can_read",
    ))


def shows_nothing(result) -> bool:
    """Whether a ``permission_read`` result that allows the record leaves out every field."""
    return getattr(result, "fields", None) is not None and not result.fields


def names_any_record(request, model_class) -> bool:
    """Whether the caller may link to, and see the name of, every record of ``model_class``.

    Where the model leaves the decision to the grants, a superuser may, who often has none, and an API key with the read
    right, which it has for every record.
    """
    from lex.api.views.model_entries.FilterValues import uses_default_read_permission
    from lex.core.models.LexModel import UserContext

    if not uses_default_read_permission(model_class):
        return False
    api_key = UserContext._api_key_context(request)
    return is_superuser(request) or api_key is not None and "read" in api_key.keycloak_scopes


def is_readable(request, instance) -> bool:
    """Whether the caller may see ``instance``.

    Judged by ``permission_read`` and an overridden ``can_read`` for this record,
    as the lists do: a record that shows no field is not there.
    Models without ``permission_read`` (plain Django models) and the audit
    trail, whose own ``permission_read`` allows everyone while its list
    judges each entry by the record it names, use the list endpoint's rule.
    """
    from lex.api.views.model_entries.filter_backends import apply_read_restriction

    audit_trail = strict("READ_SURFACES") and type(instance).__name__ in ("AuditLog", "AuditLogStatus")
    if audit_trail or not hasattr(instance, "permission_read"):
        queryset = type(instance)._default_manager.filter(pk=instance.pk)
        return apply_read_restriction(queryset, request).exists()
    result = read_result(request, instance)
    if not result.allowed or shows_nothing(result) or not can_read_shows(request, instance):
        return False
    return children_readable(request, instance)


def children_readable(request, instance) -> bool:
    """Whether the caller may read ``instance`` as every model that inherits from its model holds it (:func:`as_children`).

    The parent's fields belong to the child's record, which must not be shown by another address (LEX_SEC_NOT_FOUND).
    """
    return not strict("NOT_FOUND") or all(
        names_any_record(request, type(child)) or is_readable(request, child)
        for child in as_children(instance, deep=False)
    )


def _camel_to_snake(name: str) -> str:
    name = re.sub("(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub("([a-z0-9])([A-Z])", r"\1_\2", name).lower()


def _field_name(key: str, model_fields: Mapping[str, Any]) -> Optional[str]:
    if key in model_fields:
        return key
    snake = _camel_to_snake(key)
    if snake in model_fields:
        return snake
    for field in model_fields.values():
        if getattr(field, "attname", None) in (key, snake):
            return field.name
    return None


def _keys(records: Any) -> set:
    """The keys of a list of related records, given as records or keys, as text."""
    if records is None or isinstance(records, (str, bytes)) or not isinstance(records, Iterable):
        records = [] if records in (None, "") else [records]
    return {str(getattr(one, "pk", one)) for one in records}


def value_changed(serializer, key: str, raw: Any, instance, name: str, dotted: bool = False) -> bool:
    if not dotted and instance._meta.get_field(name).many_to_many:
        given = serializer.fields.get(key) if serializer is not None else None
        if isinstance(given, ManyRelatedField):
            try:
                raw = given.to_internal_value(raw)  # they may be named by something else than their key
            except Exception:
                return True
        return _keys(raw) != _keys(getattr(instance, name).values_list("pk", flat=True))
    field = serializer.fields.get(key) if serializer is not None else None
    try:
        if field is not None:
            new_value = field.to_internal_value(raw)
        else:
            # Not in the serializer (e.g. a withheld field): compare as the model field would store it.
            model_field = instance._meta.get_field(name)
            if getattr(model_field, "is_relation", False):
                old_pk = getattr(instance, model_field.attname, None)
                raw_pk = getattr(raw, "pk", raw)
                return str(raw_pk) != str(old_pk) if raw_pk not in (None, "") or old_pk is not None else False
            new_value = model_field.to_python(raw)
    except Exception:
        return True
    try:
        old_value = field.get_attribute(instance) if dotted else getattr(instance, name, None)
    except Exception:
        return True
    if hasattr(old_value, "pk") and not hasattr(new_value, "pk"):
        old_value = old_value.pk
    if hasattr(new_value, "pk") and hasattr(old_value, "pk"):
        return new_value.pk != old_value.pk
    return new_value != old_value


def _key_fields(model_class) -> set:
    """The names of the fields that hold the primary key, those of the models it inherits from included."""
    return {field.name for field in model_class._meta.concrete_fields
            if field.primary_key or getattr(field.remote_field, "parent_link", False)}


def changed_keys(instance, data: Mapping[str, Any], serializer=None) -> list:
    """The names in ``data`` that would give ``instance`` another primary key, which an update never does.

    Django stores a record with another key as a second record. The same value sent back changes nothing, and neither
    does a field that ``serializer`` doesn't write.
    """
    if not isinstance(data, Mapping):
        return []  # the serializer refuses it
    keys = _key_fields(type(instance))
    model_fields, found = {name: instance._meta.get_field(name) for name in keys}, []
    for name, raw in (data or {}).items():
        given = serializer.fields.get(name) if serializer is not None else None
        if serializer is not None and (given is None or given.read_only):
            continue
        source = source_of(name, given)
        if source is not None and "." in source:
            continue  # another record's key, or which record is linked
        field = field_behind(type(instance), source) if source is not None else _field_name(name, model_fields)
        if field in keys and str(getattr(raw, "pk", raw)) != str(getattr(instance, model_fields[field].attname)):
            if value_changed(serializer, name, raw, instance, field):
                found.append(name)
    return found


def key_denial(instance, data: Mapping[str, Any], serializer=None) -> Optional[Response]:
    """The 400 answer for an update that names another primary key, whoever asks, or ``None``."""
    found = changed_keys(instance, data, serializer)
    message = "The key of a record can't be changed."
    return Response({name: [message] for name in found}, status=status.HTTP_400_BAD_REQUEST) if found else None


def keep_key(instance, values: dict) -> None:
    """Put ``instance``'s own key into the validated ``values`` of an update, as it is stored."""
    for name in _key_fields(type(instance)) & set(values):
        values[name] = getattr(instance, name)


def readable_names(request, instance, names: set) -> set:
    """Which of the fields ``names`` the caller sees on ``instance``: the rule of the lists and the form, an overridden
    ``can_read`` included. That one names no many-to-many fields, so ``permission_read`` decides about them."""
    from lex.api.serializers.base_serializers import LexSerializer

    result = read_result(request, instance)
    allowed = set(result.get_fields(names)) if hasattr(result, "get_fields") else set(names)
    shown = guarded(
        LexSerializer().readable_field_names, instance, request, deny=set(), allow=set(names),
        what=f"{type(instance).__name__}.can_read",
    )
    many = {field.name for field in instance._meta.many_to_many}
    return (allowed & many) | (set(shown) & (names - many))


def edit_result(request, instance):
    """``permission_edit`` for one record; everything where the model has none."""
    from lex.core.models.LexModel import PermissionResult, UserContext

    if not hasattr(instance, "permission_edit"):
        return PermissionResult.allow_all("no permission_edit")
    return guarded(
        instance.permission_edit,
        UserContext.from_request(request, instance),
        deny=PermissionResult.deny("permission_edit raised"),
        allow=PermissionResult.allow_all("permission_edit raised (legacy allow)"),
        what=f"{type(instance).__name__}.permission_edit",
    )


def edit_violations(request, instance, data: Mapping[str, Any], serializer=None,
                    ignore: Iterable[str] = ()) -> Optional[list]:
    """Fields in ``data`` the caller may not change, or ``None`` if the record is not editable at all.

    Only keys that name editable model fields are checked, many-to-many fields
    included, and only when the value actually changes — the same rules as
    ``@add_permission_checks``. A field the caller may not read counts whatever
    its value, so that the answer is always the same.

    A key is the name of a serializer's field, which may stand for a model field of another name
    (:mod:`lex.api.utils.field_sources`), or for one of a related record, which that record's own rules decide.
    """
    if not hasattr(instance, "permission_edit"):
        return []
    result = edit_result(request, instance)
    model_fields = {f.name: f for f in (*instance._meta.concrete_fields, *instance._meta.many_to_many)}
    if not result.allowed:
        return None
    editable = set(result.get_fields(set(model_fields)))
    readable = readable_names(request, instance, set(model_fields))
    skip = set(CONTROL_KEYS) | set(ignore)
    violations = []
    other_key = set(changed_keys(instance, data, serializer))
    for key, raw in _sent(serializer, data):
        if key in other_key:
            source = source_of(key, serializer.fields.get(key) if serializer is not None else None)
            name = field_behind(type(instance), source) if source is not None else _field_name(key, model_fields)
            if name not in editable:
                violations.append(key)
            continue  # whoever may edit it is told why by key_denial
        if key in skip or key.startswith(("lexReserved", "lex_reserved")) or key.endswith("__short_description"):
            continue
        given = serializer.fields.get(key) if serializer is not None else None
        source = source_of(key, given)
        if given is not None and given.read_only and (source is not None or related_path(key, given)):
            continue  # nothing is written
        nested = _nested_write_refused(request, instance, source or key, raw, given)
        if nested is not None:
            if nested:
                violations.append(key)
            continue
        name = source and field_behind(type(instance), source)
        name = name if name in model_fields else _field_name(key, model_fields)
        if name is None:
            continue
        field = model_fields[name]
        dotted = source is not None and "." in source and field_behind(type(instance), source) == name
        if dotted and field.is_relation:
            try:
                raw = given.to_internal_value(raw)
            except Exception:
                pass  # refused by the validation, if the caller may write it at all
            if name not in readable or _related_write_refused(request, instance, source, raw, name in editable):
                violations.append(key)
            continue
        if not getattr(field, "editable", True) or field.primary_key:
            continue
        if name in editable:
            continue
        if field.many_to_many and hasattr(data, "getlist") and key in data:
            raw = data.getlist(key)  # A form sends one value per related record.
        if name not in readable or value_changed(serializer, key, raw, instance, name, dotted):
            violations.append(key)
    return violations


def is_sent(name: str, field, data) -> bool:
    """Whether ``data`` has a value for ``field``. A form names a nested one's values ``name.x`` or ``name[0]x``."""
    return name in data or isinstance(field, BaseSerializer) and hasattr(data, "getlist") and any(
        key.startswith((f"{name}.", f"{name}[")) for key in data)


def _sent(serializer, data) -> list:
    """The names and values in ``data``, with the nested records that a form sends in pieces."""
    found = list((data or {}).items())
    if serializer is not None and hasattr(data, "getlist"):
        found += [(name, field.get_value(data)) for name, field in serializer.fields.items()
                  if isinstance(field, BaseSerializer) and name not in data and is_sent(name, field, data)]
    return found


def _written_row(nested, given: Mapping) -> dict:
    """The values that ``nested`` writes from the row ``given``, which was sent or shown, in a form to compare.

    Raises ``LookupError`` for a row without one of them, or with one that no answer shows.
    """
    row = {}
    for name, field in nested.fields.items():
        if field.read_only:
            continue
        if field.write_only:
            if is_sent(name, field, given):
                raise LookupError(name)
            continue
        raw = field.get_value(given)
        if raw is empty:
            raise LookupError(name)
        row[name] = _written_value(field, raw)
    return row


def _written_value(field, raw: Any) -> Any:
    if raw is None:
        return None
    if isinstance(field, ListSerializer):
        return sorted((_written_row(field.child, one) for one in raw), key=repr)
    if isinstance(field, BaseSerializer) and hasattr(field, "fields"):
        return _written_row(field, raw)
    try:
        value = field.to_internal_value(raw)
    except Exception:
        return "as sent", raw  # refused by the validation
    if isinstance(field, ManyRelatedField):
        return sorted(repr(getattr(one, "pk", one)) for one in value)
    return getattr(value, "pk", value)


def _complete_row(nested, given) -> Optional[dict]:
    """:func:`_written_row` of a row that was sent, or of a record as the caller was shown it; ``None`` if it lacks one."""
    try:
        return _written_row(nested, given if isinstance(given, Mapping) else nested.to_representation(given))
    except Exception:
        return None


def _protected(request, record, nested) -> bool:
    """Whether the caller may not change ``record`` at all, or a record below it that ``nested`` writes too."""
    if not is_readable(request, record):
        return False  # refused by itself, see ``LexSerializer.refused_related``
    if _violations(request, record, {}, nested) is None:
        return True
    for field in nested.fields.values():
        inner = field.child if isinstance(field, ListSerializer) else field
        if field.read_only or not isinstance(inner, BaseSerializer) or not hasattr(inner, "fields"):
            continue
        try:
            found = field.get_attribute(record)
            below = list(found.all() if hasattr(found, "all") else found) if inner is not field else [found]
        except Exception:
            continue  # there is no such record
        if any(hasattr(one, "_meta") and _protected(request, one, inner) for one in below):
            return True
    return False


def _nested_write_refused(request, instance, source: str, raw: Any, given) -> Optional[bool]:
    """Whether the caller may not write ``raw`` through a nested serializer, or ``None`` when no record is written so.

    Each related record decides by its own rules, as if it were changed itself. Whether other records may be linked is
    decided by the foreign key or the many-to-many field, as for any other change of it.

    A record that may not be changed at all may be sent with exactly the values it was shown with. The project's
    ``update`` gets them, as it might take a missing record for a removed one. If it gets no keys, it can only write
    the whole list anew, so there every such record must be sent, once.
    """
    many = isinstance(given, ListSerializer)
    nested = given.child if many else given
    if not isinstance(nested, BaseSerializer) or not hasattr(nested, "fields") or given.read_only or "." in source:
        return None
    try:
        related = getattr(instance, source, None)
        stored = list(related.all()) if many and related is not None else [related]
    except Exception:
        return None
    sent = raw if many and isinstance(raw, (list, tuple)) else [raw]
    if not all(isinstance(one, Mapping) for one in sent) or not all(hasattr(one, "_meta") for one in stored):
        return None
    model = type(stored[0]) if stored else getattr(getattr(nested, "Meta", None), "model", None)
    if model is None:
        return None
    by_key, kept, closed = {str(record.pk): record for record in stored}, set(), set()
    key_field = next((name for name, field in nested.fields.items()
                      if field.source in ("id", "pk", model._meta.pk.name)), None)
    for one in sent:
        key = one.get(key_field) if key_field is not None else None
        if key in (None, "") or not many and nested.fields[key_field].read_only:
            if many:
                kept.add(None)
                continue  # a new record
            key = stored[0].pk
        key = str(key)
        kept.add(key)
        record = by_key.get(key) or _stored(model, key)
        if record is None:
            continue
        violations = _violations(request, record, one, nested) if is_readable(request, record) else None
        if violations:
            return True
        if violations is None:
            shown = _complete_row(nested, record)
            if key in closed or key not in by_key or shown is None or _complete_row(nested, one) != shown:
                return True
            closed.add(key)
    if many and (key_field is None or nested.fields[key_field].read_only):
        protected = [_protected(request, record, nested) for record in stored]
        if any(protected):
            shown = [_complete_row(nested, record) for record in stored]
            rows = [_complete_row(nested, one) for one in sent]
            if any(closed_one and (row is None or rows.count(row) != shown.count(row))
                   for closed_one, row in zip(protected, shown)):
                return True
    linked = not many or any(field.name == source for field in instance._meta.many_to_many)
    return None if linked and kept != set(by_key) else False


def _stored(model, key):
    try:
        return model._base_manager.filter(pk=key).first()
    except (TypeError, ValueError, ValidationError):
        return None


def _related_write_refused(request, instance, source: str, value: Any, editable: bool) -> bool:
    """Whether the caller may not write ``value`` to ``source``, a field of a record ``instance`` leads to.

    Every record on the way must be readable, and the last one's ``permission_edit`` must allow the field. Where there
    is no such record, or its key is written, the foreign key itself would change: ``editable`` says whether it may.
    """
    step, rest = source.split(".", 1)
    record = getattr(instance, step, None)
    if record is None:
        return not editable
    if not is_readable(request, record):
        return True
    behind = field_behind(type(record), rest)
    if "." not in rest:
        if behind == record._meta.pk.name:
            return not editable and str(value) != str(record.pk)
        violations = _violations(request, record, {rest: value})
        return violations is None or bool(violations)
    if behind is None or behind not in readable_names(request, record, {behind}):
        return True
    rule = edit_result(request, record)
    return _related_write_refused(
        request, record, rest, value, bool(rule.allowed) and behind in rule.get_fields({behind}))


def as_children(instance, deep: bool = True) -> list:
    """The same record as the models that inherit from its model hold it (multi-table inheritance).

    Whoever writes a parent's row writes the child's record, so the child's rules count as well.
    ``deep``: with the models that inherit from those.
    """
    found = []
    meta = getattr(type(instance), "_meta", None)
    for relation in meta.get_fields(include_hidden=True) if meta is not None else ():
        if isinstance(relation, OneToOneRel) and relation.parent_link:
            child = relation.related_model._base_manager.filter(**{relation.field.attname: instance.pk}).first()
            if child is not None:
                found += [child, *(as_children(child) if deep else ())]
    return found


def is_django_auth_model(model) -> bool:
    """Django's user, group and permission models (no lex permission hooks)."""
    from django.contrib.auth import get_user_model
    from django.contrib.auth.models import Group, Permission

    return model in (get_user_model(), Group, Permission)


@functools.lru_cache(maxsize=None)
def is_history_model(model) -> bool:
    """A history table: lex's ``Historical*`` (Level 1) or ``MetaHistorical*`` (Level 2) models."""
    try:
        names = {field.name for field in model._meta.get_fields()}
    except Exception:
        return False
    return "history_id" in names or "meta_history_id" in names


def write_denial(request, model_class) -> Optional[Response]:
    """The 400 answer for any write (create, update, delete) the model only allows superusers, or ``None``.

    * History rows are the record of what was true and when; only a superuser
      may correct them through the API (``LEX_SEC_HISTORY_WRITE``).
    * Django's users, groups and permissions have no permission hooks; only a
      superuser may change them through the generic API (``LEX_SEC_INTERNAL``).
    """
    if is_superuser(request):
        return None
    if strict("HISTORY_WRITE") and is_history_model(model_class):
        return refusal("EDIT_NOT_ALLOWED", "History records can only be changed by a superuser.")
    if strict("INTERNAL") and is_django_auth_model(model_class):
        return refusal("EDIT_NOT_ALLOWED", f"Only a superuser may change a {model_class.__name__}.")
    return None


def list_denied(request, model_class) -> bool:
    """A model's own ``permission_list`` refuses the caller (the list then answers 404).

    Only an override is consulted: LexModel's default reads the Keycloak
    ``list`` scope and would close every list of a project without scopes.
    """
    from lex.core.models.LexModel import LexModel, UserContext

    hook = getattr(model_class, "permission_list", None)
    if hook is None or hook is getattr(LexModel, "permission_list", None):
        return False
    instance = model_class()
    allowed = guarded(
        instance.permission_list,
        UserContext.from_request(request, instance),
        deny=False,
        allow=True,
        what=f"{model_class.__name__}.permission_list",
    )
    return not allowed


#: A record's fields that hold why its calculation failed.
REASON_FIELDS = frozenset({"calculation_error_message", "error_message"})


def reason_shown(model_class, visible) -> bool:
    """Whether a caller who sees the fields ``visible`` of a record may read why it failed, the traceback included.

    ``visible`` is ``None`` when no rule limits the fields. A model without such a field tells it to its readers.
    """
    if visible is None or model_class is None:
        return True
    return bool(visible) and REASON_FIELDS & {field.name for field in model_class._meta.concrete_fields} <= set(visible)


def error_detail(body: Mapping[str, Any]) -> dict:
    """``body`` without its ``traceback`` key unless tracebacks may be shown (LEX_SEC_TRACEBACKS)."""
    cleaned = dict(body)
    if "traceback" in cleaned and not expose_tracebacks():
        cleaned.pop("traceback")
    return cleaned


def refusal(code: str, detail: str, **extra) -> Response:
    """A 400 answer ``{code, detail, error, **extra}`` for a refused request.

    Refusals never answer 403 (the bundled frontend signs the user out on a
    403); ``error`` repeats ``detail`` for clients that read the old key.
    """
    body = {"code": code, "detail": detail, "error": detail}
    body.update(extra)
    return Response(body, status=status.HTTP_400_BAD_REQUEST)


def _violations(request, instance, data: Mapping[str, Any], serializer=None,
                ignore: Iterable[str] = ()) -> Optional[list]:
    """:func:`edit_violations` of the record, and of the same record as inheriting models hold it."""
    violations = edit_violations(request, instance, data, serializer, ignore)
    for child in as_children(instance) if violations is not None else ():
        more = edit_violations(request, child, data, serializer, ignore)
        if more is None:
            return None
        violations = sorted({*violations, *more})
    return violations


def edit_denial(request, instance, data: Mapping[str, Any], serializer=None,
                ignore: Iterable[str] = ()) -> Optional[Response]:
    """The 400 answer for a write the caller may not make, or ``None``.

    A record whose ``permission_edit`` denies everything refuses every write,
    including ones that name no field (calculate, cancel).
    """
    if not strict("EDIT"):
        return None
    violations = _violations(request, instance, data, serializer, ignore)
    if violations is None:
        return refusal("EDIT_NOT_ALLOWED", f"You may not edit this {type(instance).__name__}.")
    if violations:
        return refusal(
            "EDIT_NOT_ALLOWED",
            "You may not edit: " + ", ".join(sorted(violations)) + ".",
            fields={key: "Not editable." for key in sorted(violations)},
        )
    return None


def delete_allowed(request, instance) -> bool:
    """``permission_delete`` for one record (fail-closed aware)."""
    from lex.core.models.LexModel import UserContext

    if hasattr(instance, "permission_delete"):
        return bool(
            guarded(
                instance.permission_delete,
                UserContext.from_request(request, instance),
                deny=False,
                allow=True,
                what=f"{type(instance).__name__}.permission_delete",
            )
        )
    if hasattr(instance, "can_delete"):
        return bool(guarded(instance.can_delete, request, deny=False, allow=True, what="can_delete"))
    return True


def filled_record(model_class, validated_data):
    """An unsaved ``model_class`` carrying the request's validated values.

    Only concrete fields are set (a foreign key as its related object); many-to-many
    values and serializer-only fields are left out, as ``save()`` would set them later.
    """
    concrete = {field.name for field in model_class._meta.concrete_fields}
    values = {name: value for name, value in (validated_data or {}).items() if name in concrete}
    return model_class(**values)


def ask_create(request, instance) -> bool:
    """``permission_create`` (or legacy ``can_create``) on ``instance``, raising as the hook raises."""
    from lex.core.models.LexModel import UserContext

    if hasattr(instance, "permission_create"):
        return bool(instance.permission_create(UserContext.from_request(request, instance)))
    if hasattr(instance, "can_create"):
        return bool(instance.can_create(request))
    return True


def create_allowed(request, model_class) -> bool:
    """``permission_create`` for a model (fail-closed aware)."""
    from lex.core.models.LexModel import UserContext

    instance = model_class()
    if hasattr(instance, "permission_create"):
        return bool(
            guarded(
                instance.permission_create,
                UserContext.from_request(request, instance),
                deny=False,
                allow=True,
                what=f"{model_class.__name__}.permission_create",
            )
        )
    if hasattr(instance, "can_create"):
        return bool(guarded(instance.can_create, request, deny=False, allow=True, what="can_create"))
    return True
