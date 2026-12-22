"""
History API View — Bitemporal timeline endpoint.

Returns the full history of a record, optionally time-travelling to
a specific system-time snapshot using the ``?as_of`` query parameter.
"""

import logging

from django.db.models import Prefetch
from lex.api.serializers.base_serializers import LexSerializer
from lex.api.security import is_readable
from lex.api.utils.temporal import parse_as_of_datetime
from lex.api.views.permissions.UserPermission import UserPermission
from rest_framework import status
from rest_framework.generics import ListAPIView
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from lex.api.utils.api_key_requests import HasAPIKey

from lex.core.security_flags import strict

logger = logging.getLogger(__name__)


class HistoryModelEntry(ListAPIView):
    """
    GET /api/{model}/{pk}/history/?as_of=<ISO datetime>

    Without ``as_of``: returns all Level 1 history records (valid time).
    With ``as_of``:    returns Level 2 meta-history snapshot at that system time.
    """

    #: Whether the serializer has a field ``edited_by``, asked once a request.
    _serializer_names_editor = None

    permission_classes = [HasAPIKey | IsAuthenticated, UserPermission]

    def list(self, request, *args, **kwargs):
        model_container = kwargs["model_container"]
        model_class = model_container.model_class
        pk = kwargs["pk"]

        if not hasattr(model_class, "history"):
            return Response(
                {"error": f"Model {model_class.__name__} does not track history."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        HistoryModel = model_class.history.model
        pk_name = model_class._meta.pk.name

        # The history of a record the caller may not read does not exist for
        # them (LEX_SEC_READ_SURFACES): who changed it and when is data too.
        if strict("READ_SURFACES") and not self._record_readable(request, model_class, HistoryModel, pk_name, pk):
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        serializers_map = (
            model_container.get_serializers_map()
            if hasattr(model_container, "get_serializers_map")
            else model_container.serializers_map
        )
        serializer_class = serializers_map.get("default")
        serializer_context = {"request": request, "view": self} if serializer_class else None

        # ── Fetch records ──
        history_qs = self._get_history_queryset(
            request, HistoryModel, pk_name, pk
        )

        # ── Serialize ──
        # A serializer for each version, as a project's own may read ``self.instance``; they share the context, and
        # with it the user's groups.
        return Response([
            self._serialize_record(record, serializer_class=serializer_class, serializer_context=serializer_context)
            for record in history_qs
        ])

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _record_readable(request, model_class, HistoryModel, pk_name, pk):
        live = model_class._default_manager.filter(pk=pk).first()
        if live is not None:
            return is_readable(request, live)
        # Deleted record: judge by its last known state.
        latest = HistoryModel.objects.filter(**{pk_name: pk}).order_by("-valid_from", "-history_id").first()
        if latest is None:
            return False  # No such record: answered like one the caller may not read, so neither tells.
        try:
            last = LexSerializer._unwrap_instance(latest)
        except Exception:
            if not strict("FAIL_CLOSED"):
                raise
            logger.exception("%s %s: its last version cannot be judged; its history is withheld", model_class.__name__, pk)
            return False
        return is_readable(request, last) if hasattr(last, "permission_read") else True

    def _get_history_queryset(self, request, HistoryModel, pk_name, pk):
        """Build the queryset, switching between valid-time and system-time."""
        as_of_param = request.query_params.get("as_of")

        if as_of_param:
            as_of_date = parse_as_of_datetime(as_of_param)
            if as_of_date:
                from lex.core.services.Bitemporal import get_queryset_as_of

                try:
                    qs = get_queryset_as_of(HistoryModel, as_of_date)
                    qs = qs.filter(**{pk_name: pk}).order_by("-valid_from")
                    return self._optimize_history_queryset(qs)
                except ValueError:
                    return HistoryModel.objects.none()

        qs = HistoryModel.objects.filter(**{pk_name: pk}).order_by(
            "-valid_from", "-history_id"
        )
        return self._optimize_history_queryset(qs)

    def _optimize_history_queryset(self, queryset):
        model = queryset.model

        try:
            model._meta.get_field("history_user")
            queryset = queryset.select_related("history_user")
        except Exception:
            pass

        try:
            relation = model._meta.get_field("meta_history")
            meta_model = relation.related_model
            queryset = queryset.prefetch_related(
                Prefetch(
                    "meta_history",
                    queryset=meta_model.objects.order_by("-sys_from"),
                )
            )
        except Exception:
            pass

        return queryset

    def _serialize_record(self, record, serializer_class=None, serializer_context=None):
        """Serialize a single history or meta-history record."""

        # Determine effective record (meta wraps history, but copies fields)
        effective_record = record

        # ── User info ──
        user_info = self._get_user_info(effective_record)

        # ── Snapshot data ──
        snapshot = self._get_snapshot(
            effective_record,
            serializer_class=serializer_class,
            serializer_context=serializer_context,
        )

        # ── System history (Level 2 meta records) ──
        system_history = self._get_system_history(record, serializer_context)

        change_reason = record.history_change_reason
        if strict("READ_SURFACES") and serializer_class and not snapshot:
            # A version the caller may not read: no editor, reason or records of it either.
            user_info, change_reason, system_history = None, None, []
        elif user_info and self._editor_hidden(effective_record, serializer_class, serializer_context, snapshot):
            user_info = None

        return {
            "history_id": record.history_id,
            "valid_from": record.valid_from,
            "valid_to": record.valid_to,
            "history_type": record.history_type,
            "change_reason": change_reason,
            "user": user_info,
            "snapshot": snapshot,
            "system_history": system_history,
        }

    def _editor_hidden(self, record, serializer_class, context, snapshot):
        """Whether the caller may not read ``edited_by`` in this version, which says who made it (LEX_SEC_READ_SURFACES)."""
        if not serializer_class or not strict("READ_SURFACES"):
            return False
        if self._serializer_names_editor is None:
            self._serializer_names_editor = "edited_by" in serializer_class(record, context=context).fields
        if self._serializer_names_editor:
            return "edited_by" not in snapshot
        model = getattr(getattr(serializer_class, "Meta", None), "model", None)
        if model is None or all(field.name != "edited_by" for field in model._meta.concrete_fields):
            return False
        # a serializer of the project's own that leaves the field out: the record's rule is asked
        judge = LexSerializer(context=context)
        return "edited_by" not in judge._resolve_target_and_visible_fields(record, context["request"])[1]

    def _get_user_info(self, record):
        """Extract user information from a history record."""
        h_user_id = getattr(record, "history_user_id", None)
        if not h_user_id:
            return None

        h_user = getattr(record, "history_user", None)
        if not h_user:
            return {"id": h_user_id, "name": "Unknown User"}

        name = (
            f"{getattr(h_user, 'first_name', '')} "
            f"{getattr(h_user, 'last_name', '')}"
        ).strip()

        if not name:
            name = (
                getattr(h_user, "username", "")
                or getattr(h_user, "email", "")
                or str(h_user).strip()
            )

        return {
            "id": h_user.id,
            "email": getattr(h_user, "email", ""),
            "name": name,
        }

    def _get_snapshot(self, record, serializer_class=None, serializer_context=None):
        """Serialize the data fields of a history record."""
        if serializer_class:
            serializer = serializer_class(record, context=serializer_context or {})
            return serializer.data

        # Fallback: manual field serialization
        CONTROL_FIELDS = {
            "history_id", "valid_from", "valid_to", "history_type",
            "history_change_reason", "history_user", "history_user_id",
            "history_relation",
            "meta_history_id", "sys_from", "sys_to", "meta_history_type",
            "meta_history_change_reason", "meta_history_user",
            "meta_history_user_id", "history_object", "history_object_id",
            "meta_task_name", "meta_task_status", "instance_type",
        }

        snapshot = {}
        for field in record.__class__._meta.fields:
            if field.name in CONTROL_FIELDS:
                continue
            val = getattr(record, field.name)
            if hasattr(val, "isoformat"):
                val = val.isoformat()
            elif not isinstance(val, (str, int, float, bool, type(None), list, dict)):
                val = str(val)
            snapshot[field.name] = val

        return snapshot

    def _get_system_history(self, record, serializer_context=None):
        """Fetch Level 2 meta-history for a history record.

        Each of these rows says what the version said then, and is judged by that: one the caller may not read
        is left out, with its reason and times.
        """
        if not hasattr(record, "meta_history"):
            return []

        rows = record.meta_history.all()
        if serializer_context and strict("READ_SURFACES"):
            judge, request = LexSerializer(context=serializer_context), serializer_context["request"]
            rows = [meta for meta in rows if judge._resolve_target_and_visible_fields(meta, request)[1]]

        return [
            {
                "sys_from": meta.sys_from,
                "sys_to": meta.sys_to,
                "task_status": getattr(meta, "meta_task_status", "NONE"),
                "task_name": getattr(meta, "meta_task_name", None),
                "change_reason": getattr(
                    meta, "meta_history_change_reason", None
                ),
            }
            for meta in rows
        ]
