from django.core.files.storage import default_storage
from django.http import FileResponse
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey

from lex.api.views.file_operations.FileDownload import RequestedFileMixin
from lex.audit_logging.utils.file_operation_audit import ACTION_DOWNLOAD


class SharePointFileDownload(RequestedFileMixin, APIView):
    model_collection = None
    http_method_names = ['get']
    permission_classes = [HasAPIKey | IsAuthenticated]
    audit_action = ACTION_DOWNLOAD

    def audit_request_payload(self, request, *args, **kwargs):
        return {
            "pk": request.query_params.get("pk"),
            "field": request.query_params.get("field"),
            "storage": "SHAREPOINT",
            "delivery": "stream",
        }

    def get(self, request, *args, **kwargs):
        file, refusal = self.requested_file(request, kwargs['model_container'])
        if refusal is not None:
            return refusal

        self.record_audit(filename=file.name)

        return FileResponse(default_storage.open(file.name, "rb"))
