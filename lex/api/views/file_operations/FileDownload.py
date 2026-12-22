import os
from io import BytesIO

from django.core.exceptions import FieldDoesNotExist, ValidationError
from django.db import models
from django.http import FileResponse, JsonResponse
from django_sharepoint_storage.SharePointCloudStorageUtils import get_server_relative_path
from django_sharepoint_storage.SharePointContext import SharePointContext
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey

from lex.api.security import is_readable
from lex.audit_logging.mixins.FileOperationAuditMixin import FileOperationAuditMixin
from lex.audit_logging.utils.file_operation_audit import ACTION_DOWNLOAD
from lex.core.security_flags import strict


# Assuming HasAPIKey is imported from your custom permissions


def _file_size(file_obj):
    """Byte size of the served file, or ``None`` when the storage can't say."""
    try:
        return file_obj.size
    except Exception:
        return None


class RequestedFileMixin(FileOperationAuditMixin):
    """The file a request names by ``pk`` and ``field``, for every endpoint that gives a file away."""

    def requested_file(self, request, model_container):
        """``(file, None)``, or ``(None, answer)`` when there is no such file for this caller."""
        model = model_container.model_class
        pk = request.query_params.get('pk')
        field_name = request.query_params.get('field')
        if not pk or not field_name:
            return None, JsonResponse({"error": "Both 'pk' and 'field' are required."}, status=400)
        not_found = JsonResponse({"error": "File not found"}, status=404)

        # Only real file fields can be downloaded; any other attribute is "not found".
        try:
            field = model._meta.get_field(field_name)
        except FieldDoesNotExist:
            field = None
        if not isinstance(field, models.FileField):
            return None, not_found

        try:
            instance = model.objects.filter(pk=pk).first()
        except (ValueError, TypeError, ValidationError):
            instance = None
        if not instance:
            return None, not_found

        self.attach_audit(instance)

        # The caller must be allowed to read the record and this field (LEX_SEC_READ_SURFACES).
        if strict("READ_SURFACES") and not self._may_read_file(request, instance, field_name):
            return None, not_found

        file_obj = getattr(instance, field_name)
        return (file_obj, None) if file_obj else (None, not_found)

    @staticmethod
    def _may_read_file(request, instance, field_name):
        from lex.api.serializers.base_serializers import LexSerializer

        # The field by the rule of the lists and the form: an overridden can_read counts too.
        return is_readable(request, instance) and field_name in LexSerializer().readable_field_names(instance, request)


class FileDownloadView(RequestedFileMixin, APIView):
    model_collection = None
    http_method_names = ['get']
    permission_classes = [HasAPIKey | IsAuthenticated]
    audit_action = ACTION_DOWNLOAD

    def audit_request_payload(self, request, *args, **kwargs):
        return {
            "pk": request.query_params.get("pk"),
            "field": request.query_params.get("field"),
            "storage": os.getenv("STORAGE_TYPE", "LOCAL"),
        }

    def get(self, request, *args, **kwargs):
        # 1. + 2. Find the record and its file, if the caller may read them
        file_obj, refusal = self.requested_file(request, kwargs['model_container'])
        if refusal is not None:
            return refusal

        self.record_audit(filename=file_obj.name, size_bytes=_file_size(file_obj))

        storage_type = os.getenv("STORAGE_TYPE", "LOCAL")

        # 3. Handle Storage Types
        if storage_type == "SHAREPOINT":
            # SharePoint typically works with the URL/Relative path structure
            shrp_ctx = SharePointContext()

            # Ensure we pass the expected URL format to SharePoint utils
            # If your util expects a relative path without leading slash:
            rel_url = file_obj.url.lstrip('/')

            target_file = shrp_ctx.ctx.web.get_file_by_server_relative_path(
                get_server_relative_path(file_obj.url)
            ).execute_query()

            binary_file = target_file.open_binary(
                shrp_ctx.ctx,
                get_server_relative_path(rel_url)
            )
            bytesio_object = BytesIO(binary_file.content)
            self.record_audit(delivery="stream")
            return FileResponse(bytesio_object)

        elif storage_type == "GCS":
            # Cloud storage usually just needs the public/signed URL
            self.record_audit(delivery="url")
            return JsonResponse({"download_url": file_obj.url})

        else:
            # LOCAL STORAGE
            # FIX: Use .path instead of .url for filesystem operations.
            # .path provides the absolute OS-specific path automatically.
            try:
                response = FileResponse(open(file_obj.path, 'rb'))
            except NotImplementedError:
                # A field with its own (non-filesystem) storage has no .path.
                response = FileResponse(file_obj.open('rb'))
            except FileNotFoundError:
                return JsonResponse({"error": "File not found on server"}, status=404)
            self.record_audit(delivery="stream")
            return response
