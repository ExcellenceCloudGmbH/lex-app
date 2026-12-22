import logging
import traceback
from collections.abc import Mapping

from lex.api.serializers.base_serializers import LexSerializer
from lex.api.filter_policy import safe_default_order
from lex.api.security import as_children, delete_allowed, edit_denial, key_denial, refusal, write_denial
from lex.api.views.model_entries.filter_backends import PrimaryKeyListFilterBackend, apply_read_restriction
from lex.api.views.model_entries.mixins.ModelEntryProviderMixin import ModelEntryProviderMixin
from lex.audit_logging.mixins.BulkAuditLogMixin import BulkAuditLogMixin
from lex.core.exceptions import resolve_exception_traceback
from lex.core.signals.ModelMutationSignal import broadcast_model_mutation
from lex.core.security_flags import strict
from rest_framework import status
from rest_framework.exceptions import NotFound
from rest_framework.generics import GenericAPIView
from rest_framework.response import Response

logger = logging.getLogger(__name__)

class ManyModelEntries(BulkAuditLogMixin, ModelEntryProviderMixin, GenericAPIView):
    filter_backends = [PrimaryKeyListFilterBackend]

    def _log_failed_bulk_request_audit_if_needed(
        self,
        *,
        action,
        targets,
        exception,
        payloads=None,
    ):
        """Persist bulk failure audits after the failed request transaction unwinds."""
        try:
            if self.flush_pending_failed_audit_logs():
                return

            if self.has_logged_failure_audit():
                return

            self.log_failed_bulk_changes(
                action,
                targets,
                payloads=payloads,
                error_traceback=resolve_exception_traceback(
                    exception,
                    fallback=traceback.format_exc(),
                ),
            )
        except Exception:
            logger.exception("Failed to write failure audit logs for bulk %s", action)

    def get_filtered_query_set(self):
        filtered_qs = self.filter_queryset(self.get_queryset())
        if self.request.method != "GET" and self._invisible_target(filtered_qs) is not None:
            raise NotFound()  # Before the checks below: a refusal says that there is such a record.
        # Check object-level permissions for each entry.
        for entry in filtered_qs:
            self.check_object_permissions(self.request, entry)
        return filtered_qs

    def _visible(self, queryset):
        """Rows the caller may read; the others do not exist for it (LEX_SEC_NOT_FOUND)."""
        if not strict("NOT_FOUND"):
            return queryset
        return apply_read_restriction(queryset, self.request)

    def _invisible_target(self, queryset):
        """A 404 when the request names a row the caller may not read."""
        if not strict("NOT_FOUND"):
            return None
        if self._visible(queryset).count() != queryset.count():
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        return None

    def _edit_denial(self, targets, data):
        """permission_edit for every row a bulk PATCH touches (LEX_SEC_EDIT), none of which gets another key."""
        by_pk, unknown = {}, []
        if isinstance(data, list) and targets:
            pk_name = self.kwargs['model_container'].pk_name
            known, key = {str(instance.pk) for instance in targets}, targets[0]._meta.pk
            fields = self.get_serializer(targets[0]).fields
            names = [name for name, field in fields.items() if field.source in (pk_name, "pk")]
            for item in data:
                name = next((name for name in (pk_name, *names) if isinstance(item, dict) and name in item), None)
                if name is not None:
                    try:
                        value = str(key.to_python(item[name]))
                    except Exception:
                        value = str(item[name])  # refused below
                    by_pk[value] = item
                    if value not in known:
                        unknown.append({name: item[name]})
        for instance in targets:
            changes = by_pk.get(str(instance.pk), {}) if isinstance(data, list) else data
            if not isinstance(changes, Mapping):
                continue  # refused by the validation
            serializer = self.get_serializer(instance)
            denial = edit_denial(self.request, instance, changes, serializer=serializer) or key_denial(
                instance, changes, serializer)
            if denial is None and isinstance(serializer, LexSerializer):
                refused = serializer.refused_related(instance, changes, partial=True)
                denial = Response(refused, status=status.HTTP_400_BAD_REQUEST) if refused else None
            if denial is not None:
                return denial
        for item in unknown:
            serializer = self.get_serializer(targets[0])
            denial = edit_denial(self.request, targets[0], item, serializer=serializer) or key_denial(
                targets[0], item, serializer)
            if denial is not None:
                return denial
        return None

    def get(self, request, *args, **kwargs):
        queryset = self._visible(safe_default_order(self.get_filtered_query_set(), request))
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def patch(self, request, *args, **kwargs):
        self.reset_failed_audit_log_state()
        denial = write_denial(request, self.kwargs['model_container'].model_class)
        if denial is not None:
            return denial
        queryset = self.get_filtered_query_set()
        missing = self._invisible_target(queryset)
        if missing is not None:
            return missing
        targets = list(queryset)
        denial = self._edit_denial(targets, request.data)
        if denial is not None:
            return denial
        serializer = self.get_serializer(queryset, data=request.data, partial=True, many=True)
        try:
            serializer.is_valid(raise_exception=True)
            # Perform bulk update and log each updated instance.
            self.perform_bulk_update(serializer)
        except Exception as exc:
            self._log_failed_bulk_request_audit_if_needed(
                action="update",
                targets=targets,
                payloads=getattr(serializer, "validated_data", None) or request.data,
                exception=exc,
            )
            raise
        broadcast_model_mutation(
            self.kwargs['model_container'].model_class._meta.model_name, "updated"
        )
        pk_name = self.kwargs['model_container'].pk_name
        return Response([d[pk_name] for d in serializer.data])

    def delete(self, request, *args, **kwargs):
        self.reset_failed_audit_log_state()
        denial = write_denial(request, self.kwargs['model_container'].model_class)
        if denial is not None:
            return denial
        queryset = self.get_filtered_query_set()
        missing = self._invisible_target(queryset)
        if missing is not None:
            return missing
        targets = list(queryset)
        # permission_delete for every row, as for a single delete (LEX_SEC_EDIT).
        if strict("EDIT"):
            refused = [instance.pk for instance in targets if not all(
                delete_allowed(request, one) for one in (instance, *as_children(instance)))]
            if refused:
                return refusal("DELETE_NOT_ALLOWED", "You may not delete some of these records.", ids=refused)
        payloads = [self.get_serializer(instance).data for instance in targets]
        try:
            # Perform bulk delete and log deletion of each instance.
            deleted_ids = self.perform_bulk_destroy(queryset)
        except Exception as exc:
            self._log_failed_bulk_request_audit_if_needed(
                action="delete",
                targets=targets,
                payloads=payloads,
                exception=exc,
            )
            raise
        broadcast_model_mutation(
            self.kwargs['model_container'].model_class._meta.model_name, "deleted"
        )
        return Response(deleted_ids)