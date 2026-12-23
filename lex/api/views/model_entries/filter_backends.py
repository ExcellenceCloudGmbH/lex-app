import base64
import logging
from collections.abc import Mapping
from functools import lru_cache
from urllib.parse import parse_qs

from django.apps import apps
from django.core.exceptions import FieldDoesNotExist
from django.db.models import OneToOneRel, Q
from lex.api.serializers.base_serializers import LexSerializer, _get_capabilities, _resolve_history_source_model
from lex.api.utils import can_read_from_payload
from lex.api.utils.helpers import get_default_read_permission_scope
from lex.core.models.LexModel import LexModel, UserContext
from rest_framework import filters

from lex.api import filter_policy
from lex.api.security import can_read_shows, is_auth_outage, names_any_record, remember, shows_nothing
from lex.api.utils.api_key_requests import is_instance_api_key_request
from lex.core.security_flags import strict, superuser_only

logger = logging.getLogger(__name__)


class PrimaryKeyListFilterBackend(filters.BaseFilterBackend):
    def filter_queryset(self, request, queryset, view):
        model_container = view.kwargs['model_container']
        ids = request.query_params.getlist('ids')
        if ids:
            ids_cleaned = [x for x in ids if x]
            return queryset.filter(**{f'{model_container.pk_name}__in': ids_cleaned})
        return queryset

    def filter_for_export(self, json_data, queryset, view):
        model_container = view.kwargs['model_container']
        decoded = base64.b64decode(json_data["filtered_export"]).decode("utf-8")
        params = parse_qs(decoded)
        ids = params.get('ids', [])
        if ids:
            ids_cleaned = [x for x in ids if x]
            return queryset.filter(**{f'{model_container.pk_name}__in': ids_cleaned})
        return queryset


class UserReadRestrictionFilterBackend(filters.BaseFilterBackend):
    ITERATOR_CHUNK_SIZE = 2000

    def filter_queryset(self, request, queryset, view):
        model_class = view.kwargs["model_container"].model_class
        return self.restrict(request, queryset, model_class.__name__)

    def restrict(self, request, queryset, name=None):
        """Return the rows of ``queryset`` the requesting user may read."""
        name = name or queryset.model.__name__

        if name == "AuditLogStatus":
            return self._handle_auditlogstatus(request, queryset)
        if name == "CalculationLog":
            return self._handle_calculationlog(request, queryset)
        if name == "AuditLog":
            return self._handle_auditlog(request, queryset)
        return self._handle_lexmodel_default(request, queryset)

    @staticmethod
    def _record_key(model_class) -> str:
        """The column with the key of the record a row stands for: a version has the one of its record."""
        return (_resolve_history_source_model(model_class) or model_class)._meta.pk.attname

    def hidden_children(self, request, model_class) -> list:
        """Per model that inherits from ``model_class``: the keys of its records the caller may not read.

        Such a record is a row of ``model_class`` too, and is not shown there either (LEX_SEC_NOT_FOUND).
        """
        if not strict("NOT_FOUND"):
            return []
        found, tracked = [], _resolve_history_source_model(model_class) or model_class
        meta = getattr(tracked, "_meta", None)
        for relation in meta.get_fields(include_hidden=True) if meta is not None else ():
            if not (isinstance(relation, OneToOneRel) and relation.parent_link):
                continue
            child = relation.related_model
            rows = child._base_manager.all()
            readable = rows if names_any_record(request, child) else self.restrict(request, rows)
            if readable is not rows:
                found.append(rows.exclude(pk__in=readable.order_by().values("pk")).order_by().values(relation.field.attname))
        return found

    def _get_default_permission_target(self, model_class):
        target_model = None
        lookup_field = None

        if isinstance(model_class, type) and issubclass(model_class, LexModel):
            target_model = model_class
            lookup_field = model_class._meta.pk.name
        else:
            candidate = getattr(model_class, "instance_type", None)
            if isinstance(candidate, type) and issubclass(candidate, LexModel):
                target_model = candidate
                lookup_field = candidate._meta.pk.name
                try:
                    model_class._meta.get_field(lookup_field)
                except FieldDoesNotExist:
                    return None, None

        if target_model is None:
            return None, None

        # Fast-path is only valid for the default LexModel permission implementation.
        if getattr(target_model, "permission_read", None) is not LexModel.permission_read:
            return None, None

        return target_model, lookup_field

    def _apply_default_permission_read_filter(self, request, queryset, target_model, lookup_field):
        ids = self.readable_ids(request, target_model)
        if ids is None:
            return queryset
        if not ids:
            return queryset.none()
        return queryset.filter(**{f"{lookup_field}__in": ids})

    @staticmethod
    def readable_ids(request, target_model, scope="read"):
        """The keys the grants let the user read under the default ``permission_read``; ``None`` for every record.

        ``scope``: another right to ask for, such as ``"export"`` under the default ``permission_export``.
        """
        resource_name = f"{target_model._meta.app_label}.{target_model.__name__}"
        user_permissions = getattr(request, "user_permissions", ()) or ()

        has_global_read = False
        allowed_ids = set()

        for perm in user_permissions:
            if not isinstance(perm, Mapping):
                continue
            if perm.get("rsname") != resource_name:
                continue

            scopes = perm.get("scopes") or ()
            if scope not in scopes:
                continue

            resource_set_id = perm.get("resource_set_id")
            if resource_set_id is None:
                has_global_read = True
                break
            allowed_ids.add(resource_set_id)

        if has_global_read:
            return None

        pk_field = target_model._meta.pk
        normalized_ids = []
        for raw_id in allowed_ids:
            try:
                normalized_ids.append(pk_field.to_python(raw_id))
            except Exception:
                normalized_ids.append(raw_id)
        return normalized_ids

    @staticmethod
    @lru_cache(maxsize=1)
    def _get_auditlog_default_permission_resource_map():
        resource_map = {}
        ambiguous_resources = set()

        for model_class in apps.get_models():
            try:
                if not (isinstance(model_class, type) and issubclass(model_class, LexModel)):
                    continue
                if getattr(model_class, "permission_read", None) is not LexModel.permission_read:
                    continue
            except Exception:
                continue

            for resource_token in {model_class._meta.model_name.lower(), model_class.__name__.lower()}:
                if resource_token in ambiguous_resources:
                    continue

                existing = resource_map.get(resource_token)
                if existing is None:
                    resource_map[resource_token] = model_class
                elif existing is not model_class:
                    ambiguous_resources.add(resource_token)
                    resource_map.pop(resource_token, None)

        return resource_map

    def _build_auditlog_db_visibility_filters(self, request):
        resource_map = self._get_auditlog_default_permission_resource_map()
        if not resource_map:
            return frozenset(), None

        global_resources = set()
        scoped_filters = []
        handled_resources = set()

        for resource_token, model_class in resource_map.items():
            permission_scope = get_default_read_permission_scope(request, model_class)
            if permission_scope is None:
                continue

            has_global_read, allowed_ids = permission_scope
            handled_resources.add(resource_token)

            if has_global_read:
                global_resources.add(resource_token)
                continue

            if not allowed_ids:
                continue

            pk_field = model_class._meta.pk
            normalized_ids = []
            for raw_id in allowed_ids:
                try:
                    normalized_ids.append(pk_field.to_python(raw_id))
                except Exception:
                    normalized_ids.append(raw_id)

            scoped_filters.append(
                Q(resource=resource_token, object_id__in=normalized_ids)
                | Q(resource=resource_token, object_id__isnull=True, payload__id__in=normalized_ids)
            )

        allowed_q = None
        if global_resources:
            allowed_q = Q(resource__in=global_resources)

        for scoped_filter in scoped_filters:
            allowed_q = scoped_filter if allowed_q is None else (allowed_q | scoped_filter)

        return frozenset(handled_resources), allowed_q

    def _handle_auditlogstatus(self, request, queryset):
        """A status row is readable iff its audit-log entry is (LEX_SEC_READ_SURFACES)."""
        if not strict("READ_SURFACES"):
            return queryset
        from lex.audit_logging.models.AuditLog import AuditLog

        audit_logs = AuditLog.objects.filter(pk__in=queryset.values("audit_log_id"))
        readable = self._handle_auditlog(request, audit_logs).values("pk")
        return queryset.filter(audit_log_id__in=readable).select_related("audit_log__content_type")  # its record decides

    def _handle_calculationlog(self, request, queryset):
        """A log is readable as in the calculation-log tree: with a record of its calculation (LEX_SEC_INTERNAL)."""
        if not superuser_only(request) or is_instance_api_key_request(request):
            return queryset
        from lex.api.views.model_entries.CalculationLogTreeView import visible_calculations

        return queryset.filter(calculationId__in=visible_calculations(request, queryset if queryset.query.where else None))

    def _handle_auditlog(self, request, queryset):
        handled_resources, allowed_q = self._build_auditlog_db_visibility_filters(request)
        residual_queryset = queryset

        if handled_resources:
            # Export and download entries are judged row by row, by the record
            # or the model they name (can_read_from_payload); the scope filter
            # below only knows payload ids.
            from lex.audit_logging.models.AuditLog import AuditLog

            scoped_rows = Q(resource__in=handled_resources)
            if strict("READ_SURFACES"):
                scoped_rows &= ~Q(action__in=AuditLog.FILE_OPERATION_ACTIONS)
            residual_queryset = queryset.exclude(scoped_rows)
            residual_q = ~scoped_rows
            if allowed_q is None:
                queryset = residual_queryset
            else:
                queryset = queryset.filter(allowed_q | residual_q)

        base_user_context = UserContext.from_request_base(request)
        excluded = []
        for row in residual_queryset.select_related("content_type").iterator(chunk_size=self.ITERATOR_CHUNK_SIZE):
            try:
                if not can_read_from_payload(request, row, base_user_context=base_user_context):
                    excluded.append(row.pk)
            except Exception as exc:
                if is_auth_outage(exc):
                    raise  # an outage answers 503/401; it never hides rows
                if strict("FAIL_CLOSED"):
                    logger.exception("audit-log visibility check raised for row %s; row hidden", row.pk)
                    excluded.append(row.pk)
                # Legacy (LEX_SEC_FAIL_CLOSED=false): allow-by-default on error
        if excluded:
            return queryset.exclude(pk__in=excluded)
        return queryset

    def _handle_lexmodel_default(self, request, queryset):
        """The rows the model's own rule shows, without the hidden records of the models that inherit from it."""
        model_class, queryset = queryset.model, self._shown_by_own_rule(request, queryset)
        for keys in self.hidden_children(request, model_class):
            queryset = queryset.exclude(**{f"{self._record_key(model_class)}__in": keys})
        return queryset

    def _shown_by_own_rule(self, request, queryset):
        target_model, lookup_field = self._get_default_permission_target(queryset.model)
        if target_model is not None and lookup_field:
            queryset = self._apply_default_permission_read_filter(
                request=request,
                queryset=queryset,
                target_model=target_model,
                lookup_field=lookup_field,
            )
            if target_model.can_read is LexModel.can_read or not strict("FILTERS"):
                return queryset  # an overridden can_read may still hide records, asked below

        excluded = filter_policy.known_unreadable(queryset.model, request)
        if excluded is None:
            excluded = [instance.pk for instance, readable in self.judged_rows(request, queryset) if not readable]
        if excluded:
            return queryset.exclude(pk__in=excluded)
        return queryset

    def judged_rows(self, request, queryset, base_ctx=None):
        """Each row of ``queryset`` with whether the user may read it, asked row by row.

        ``None`` instead of ``False``: the check raised, so the row is withheld without an answer.
        ``base_ctx`` is the user's context when the caller has built it already.
        """
        base_ctx = base_ctx or UserContext.from_request_base(request)
        model_caps = _get_capabilities(queryset.model)
        needs_unwrap = not model_caps["has_permission_read"] and not model_caps["has_can_read"]
        unwrapped_caps_cache = {}

        for instance in queryset.iterator(chunk_size=self.ITERATOR_CHUNK_SIZE):
            readable = True
            try:
                # Resolve target instance (handle Historical Records)
                if needs_unwrap:
                    target_instance = LexSerializer._unwrap_instance(instance)
                    target_class = type(target_instance)
                    target_caps = unwrapped_caps_cache.get(target_class)
                    if target_caps is None:
                        target_caps = _get_capabilities(target_class)
                        unwrapped_caps_cache[target_class] = target_caps
                else:
                    target_instance = instance
                    target_caps = model_caps

                # Check new permission system
                if target_caps['has_permission_read']:
                    user_context = base_ctx.with_instance(request, target_instance)
                    result = target_instance.permission_read(user_context)
                    # The serializer asks again for the same row; answer from memory (BUG-011).
                    remember(request, "read", target_instance, result)
                    readable = bool(result.allowed) and not (strict("FILTERS") and shows_nothing(result))
                    if readable and strict("FILTERS"):
                        # One that raises withholds the record, as in the serializer.
                        readable = can_read_shows(request, target_instance)
                # Fallback to legacy method
                elif target_caps['has_can_read'] and callable(target_instance.can_read):
                    readable = bool(target_instance.can_read(request))
                # else: allow by default if no permission method
            except Exception as exc:
                if is_auth_outage(exc):
                    raise  # an outage answers 503/401; it never hides rows
                if strict("FAIL_CLOSED"):
                    logger.exception("permission_read raised for %s row %s; row hidden", type(instance).__name__, instance.pk)
                    readable = None
                # Legacy (LEX_SEC_FAIL_CLOSED=false): allow by default on any error
            yield instance, readable


def apply_read_restriction(queryset, request):
    """Rows of ``queryset`` the user behind ``request`` may read.

    The same rule the generic list endpoint applies, for the endpoints that
    return or act on records outside it (search, export, bulk, file download).
    """
    return UserReadRestrictionFilterBackend().restrict(request, queryset)
