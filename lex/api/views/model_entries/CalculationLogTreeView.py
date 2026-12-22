from collections import defaultdict

from django.core.exceptions import ValidationError
from django.db.models import IntegerField, Q

from lex.api.views.model_entries.serializers.CalculationLogTreeSerializer import CalculationLogTreeSerializer
# import CalculationLog
from lex.audit_logging.models.CalculationLog import CalculationLog
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey

from lex.api.utils.api_key_requests import is_api_key_request
from lex.core.security_flags import superuser_only


def visible_calculations(request, logs=None):
    """The ids of the calculations whose logs the caller may read, as a query.

    A calculation is visible when one of its logs belongs to a record the caller
    may read; its other logs come with it (the sections, the records it calculated
    on the way). One whose logs name no record, or only records that are gone, is
    operator data. ``logs``: the calculations of these logs only.

    One rule for the log tree, its PDF and the ``calculationlog`` table. Each model
    is judged once, for all of its records that have a log.
    """
    from django.contrib.contenttypes.models import ContentType

    logged = CalculationLog.objects.exclude(content_type=None).exclude(object_id=None)
    if logs is not None:
        logged = logged.filter(calculationId__in=logs.order_by().values("calculationId"))
    readable = Q()
    for content_type_id in list(logged.order_by().values_list("content_type", flat=True).distinct()):
        model = ContentType.objects.get_for_id(content_type_id).model_class()
        if model is None or model is CalculationLog:
            continue
        keys = _readable_keys(request, model, logged.filter(content_type=content_type_id).order_by())
        if keys is not None:
            readable |= Q(content_type=content_type_id, object_id__in=keys)
    if not readable:
        return CalculationLog.objects.none().values("calculationId")
    return logged.filter(readable).order_by().values("calculationId")


def _readable_keys(request, model, logs):
    """The keys of the records of ``model`` with one of ``logs`` that the caller may read; ``None`` for none."""
    from lex.api.security import is_readable
    from lex.api.views.model_entries.filter_backends import apply_read_restriction

    key = model._meta.pk
    while key.remote_field is not None:            # a child model's key is its parent's
        key = key.target_field
    records = model._default_manager.all()
    if isinstance(key, IntegerField) and records.db == logs.db:
        records = records.filter(pk__in=logs.values("object_id"))
    else:                                          # a key the database does not compare with a number
        numbers = []
        for number in logs.values_list("object_id", flat=True).distinct():
            try:
                numbers.append(key.to_python(number))
            except (ValidationError, TypeError, ValueError):
                continue
        records = records.filter(pk__in=numbers)
    if is_api_key_request(request):                # a key has no grants to filter by: its records are asked one by one
        return [record.pk for record in records.iterator() if is_readable(request, record)] or None
    readable = apply_read_restriction(records, request).order_by()
    if isinstance(key, IntegerField) and records.db == logs.db:
        return readable.values("pk")
    return [int(pk) for pk in readable.values_list("pk", flat=True)] or None


def calculation_visible(request, calculation_id) -> bool:
    """A calculation's logs are visible when one of them belongs to a record the caller may read."""
    if not calculation_id:
        return False
    return visible_calculations(request, CalculationLog.objects.filter(calculationId=calculation_id)).exists()


class CalculationLogTreeView(APIView):
    permission_classes = [HasAPIKey | IsAuthenticated]

    # Bound how many log rows a single request can materialize and serialize.
    # Without this the view loaded the entire CalculationLog table (or every row
    # for a calculation) into memory at once, which contributed to backend OOMs.
    DEFAULT_LIMIT = 1000
    MAX_LIMIT = 5000

    def get(self, request, *args, **kwargs):
        # Optionally filter by a calculation_id query parameter.
        calculation_id = request.query_params.get('calculation_id')
        # Only a superuser sees every log; anyone else the logs of a calculation
        # on a record they may read (LEX_SEC_INTERNAL). Logs that belong to no
        # record are operator data.
        if superuser_only(request) and not calculation_visible(request, calculation_id):
            logs = CalculationLog.objects.none()
        elif calculation_id:
            logs = CalculationLog.objects.filter(calculationId=calculation_id)
        else:
            logs = CalculationLog.objects.all()
        logs = logs.order_by('id')

        total = logs.count()
        limit, offset = self._parse_pagination(request)
        page = list(logs[offset:offset + limit])

        # Resolve each row's child IDs in a single query for the whole page,
        # instead of one query per row inside the serializer (N+1).
        children_map = self._build_children_map(page, calculation_id)

        # Serialize the page into a flat list.
        serializer = CalculationLogTreeSerializer(
            page, many=True, context={'children_map': children_map}
        )
        return Response({
            'data': serializer.data,
            'pagination': {
                'limit': limit,
                'offset': offset,
                'total': total,
                'has_more': offset + len(page) < total,
            },
        })

    def _parse_pagination(self, request):
        try:
            limit = int(request.query_params.get('limit', self.DEFAULT_LIMIT))
        except (TypeError, ValueError):
            limit = self.DEFAULT_LIMIT
        try:
            offset = int(request.query_params.get('offset', 0))
        except (TypeError, ValueError):
            offset = 0
        limit = max(1, min(limit, self.MAX_LIMIT))
        offset = max(0, offset)
        return limit, offset

    @staticmethod
    def _build_children_map(page, calculation_id):
        children_map = defaultdict(list)
        parent_ids = [log.id for log in page]
        if not parent_ids:
            return children_map
        children = CalculationLog.objects.filter(parent_log_id__in=parent_ids)
        if calculation_id:
            children = children.filter(calculationId=calculation_id)
        for parent_id, child_id in (
            children.order_by('id').values_list('parent_log_id', 'id')
        ):
            children_map[parent_id].append(child_id)
        return children_map
