from django.contrib.postgres.search import SearchVector
from lex.api.filter_policy import hidden_fields, judged_by_record, safe_default_order, searchable_fields
from lex.api.serializers.base_serializers import LexSerializer
from lex.api.views.model_entries.filter_backends import apply_read_restriction
from lex.api.views.permissions.UserPermission import UserPermission
from lex.core.security_flags import strict
from lex.process_admin.models.ModelCollection import ModelCollection
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey

EXCLUDED_MODELS = {'calculationdashboard', 'user', 'group', 'permission', 'contenttype', 'userchangelog',
                   'calculationlog', 'log', 'streamlit', 'reflex'}
EXCLUDED_TYPES = {'FloatField', 'BooleanField', 'IntegerField', "FileField", "ForeignKey", "XLSXField", "PDFField", "ImageField"}


class Search(APIView):
    permission_classes = [HasAPIKey | IsAuthenticated]
    model_collection: ModelCollection = None

    def get(self, request, *args, **kwargs):
        # api/global-search/<query> or api/global-search/?q=<query>
        query = self.kwargs.get('query') or request.query_params.get('q', '')
        if not query.strip():
            return Response("No match found")
        allMatches = []
        for model in self.model_collection.all_containers:
            temp_view = APIView(kwargs={'model_container': model})
            if model.id not in EXCLUDED_MODELS and UserPermission().has_permission(request=request, view=temp_view):
                names = self._searched_names(model, request)
                if not names:
                    continue
                tempMatch = model.model_class.objects.annotate(search=SearchVector(*names)).filter(search=query)
                # The model's own order may follow a field that some records hide.
                tempMatch = safe_default_order(tempMatch, request)
                if strict("READ_SURFACES"):
                    # Only rows the caller may read are search results (LEX_SEC_READ_SURFACES).
                    tempMatch = apply_read_restriction(tempMatch, request)
                if strict("FILTERS"):
                    tempMatch = self._matched_in_sight(tempMatch, names, query, request)
                for match in tempMatch:
                    if UserPermission().has_object_permission(request=request, view=temp_view, obj=match):
                        matchObj = {"id": str(match.pk), "type": model.title, "model": model.id,
                                    "url": f'/{model.id}/{match.pk}/show', "content": {
                                "id": str(match.pk),
                                "label": 'Model: ' + model.title ,
                                "description": str(match)}}
                        allMatches.append(matchObj)

        if allMatches:
            result = {"data": allMatches, "total": len(allMatches)}
            return Response(result)
        else:
            return Response("No match found")

    @staticmethod
    def _searched_names(container, request) -> list:
        """The model's own fields this search looks at (LEX_SEC_FILTERS: only what the API gives out)."""
        fields = container.model_class._meta.get_fields(include_parents=False)
        if strict("FILTERS"):
            given = searchable_fields(container, request)
            fields = [field for field in fields if field in given]
        else:
            fields = [field for field in fields if field.concrete and not field.many_to_many]
        return [field.name for field in fields if field.get_internal_type() not in EXCLUDED_TYPES]

    @staticmethod
    def _matched_in_sight(matches, names, query, request):
        """The matches found in a field their record shows to the caller (LEX_SEC_FILTERS).

        A record that hides one of the searched fields is searched again without it, so the result does not
        depend on what is hidden.
        """
        if not judged_by_record(matches.model):
            return matches
        found, serializer = list(matches), LexSerializer()
        hidden_by_key = {match.pk: frozenset(hidden_fields(serializer, match, request) & set(names)) for match in found}
        in_sight = {key for key, hidden in hidden_by_key.items() if not hidden}
        for hidden in set(hidden_by_key.values()) - {frozenset()}:
            shown = [name for name in names if name not in hidden]
            keys = [key for key, one in hidden_by_key.items() if one == hidden]
            if shown:
                again = matches.model.objects.filter(pk__in=keys).annotate(search=SearchVector(*shown))
                in_sight.update(again.filter(search=query).values_list("pk", flat=True))
        return [match for match in found if match.pk in in_sight]
