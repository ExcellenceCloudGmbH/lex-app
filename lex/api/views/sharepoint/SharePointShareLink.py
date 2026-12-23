import os

from django.http import JsonResponse
from django_sharepoint_storage.SharePointCloudStorageUtils import get_server_relative_path
from django_sharepoint_storage.SharePointContext import SharePointContext
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey

from lex.api.views.file_operations.FileDownload import RequestedFileMixin
from lex.audit_logging.utils.file_operation_audit import ACTION_DOWNLOAD


class SharePointShareLink(RequestedFileMixin, APIView):
    model_collection = None
    http_method_names = ['get']
    permission_classes = [HasAPIKey | IsAuthenticated]
    # Handing out an edit link is how the file leaves the system here, so it
    # is audited as a download — the payload's `delivery` says which form.
    audit_action = ACTION_DOWNLOAD

    def audit_request_payload(self, request, *args, **kwargs):
        return {
            "pk": request.query_params.get("pk"),
            "field": request.query_params.get("field"),
            "storage": "SHAREPOINT",
            "delivery": "share_link",
        }

    def get(self, request, *args, **kwargs):
        file, refusal = self.requested_file(request, kwargs['model_container'])
        if refusal is not None:
            return refusal

        self.record_audit(filename=file.name)
        shrp_ctx = SharePointContext()

        file = shrp_ctx.ctx.web.get_file_by_server_relative_path(get_server_relative_path(file.url)).get().execute_query()
        share_link = str(os.getenv(
            'FILE_PREVIEW_LINK_BASE')) + "sourcedoc={" + file.unique_id + "}&action=default&mobileredirect=true"

        self.record_audit(sharepoint_unique_id=file.unique_id)

        return JsonResponse({"share_link": share_link})
