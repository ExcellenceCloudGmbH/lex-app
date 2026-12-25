import copy

from lex.process_admin.models.ModelCollection import ModelCollection
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from lex.api.utils.api_key_requests import HasAPIKey
from lex.utilities.utils.signature_utils import safe_signature


class ModelStructureObtainView(APIView):
    http_method_names = ["get"]
    permission_classes = [HasAPIKey | IsAuthenticated]

    # These must be set when wiring up the view:
    model_collection = None
    get_model_structure_func = None
    get_container_func = None
    get_hidden_historical_models_func = None

    def _is_keycloak_excluded_model(self, node_key):
        """Check if a model is excluded from Keycloak sync and should always be visible."""
        try:
            from lex.lex_app.keycloak_exclusions import is_keycloak_sync_excluded_model
            model_container = self.get_container_func(node_key)
            model_class = model_container.model_class
            if hasattr(model_class, '_meta'):
                app_label = model_class._meta.app_label
                model_name = model_class.__name__
                return is_keycloak_sync_excluded_model(app_label, model_name)
        except Exception:
            pass
        return False

    def delete_restricted_nodes_from_model_structure(self, tree, request):
        """
        Recursively remove nodes the user cannot list. Uses the new permission system.
        """
        for key in list(tree.keys()):
            node = tree[key]
            # If it's a leaf node representing a model, check list permission
            if node.get("type") == "Model":
                # Models excluded from Keycloak sync should always be visible
                if self._is_keycloak_excluded_model(key):
                    continue

                try:
                    model_container = self.get_container_func(key)
                    # Instantiate the model to call its permission check method
                    model_instance = model_container.model_class()

                    # Check permission using new system if available
                    can_list = False
                    if hasattr(model_instance, 'permission_list'):
                        from lex.core.models.LexModel import UserContext
                        user_context = UserContext.from_request(request, model_instance)
                        can_list = model_instance.permission_list(user_context)
                    elif hasattr(model_instance, "can_list"):
                        can_list = model_instance.can_list(request)
                    else:
                        # Default to allow if no permission method
                        can_list = True

                    if not can_list:
                        del tree[key]
                        continue

                except Exception:
                    # If we can't get a container or check permissions, remove it for safety
                    del tree[key]
                    continue

            # Recurse into children
            if "children" in node and isinstance(node["children"], dict):
                self.delete_restricted_nodes_from_model_structure(
                    node["children"], request
                )
                # Remove folders that no longer contain any visible descendants.
                if not node["children"]:
                    del tree[key]

    def get(self, request, *args, **kwargs):
        # 1) Copy the raw tree
        structure = copy.deepcopy(self.get_model_structure_func())
        historical_models = copy.deepcopy(
            self.get_hidden_historical_models_func()
            if self.get_hidden_historical_models_func
            else {}
        )

        # 2) Prune nodes the user is not authorized to see
        self.delete_restricted_nodes_from_model_structure(structure, request)
        self.delete_restricted_nodes_from_model_structure(historical_models, request)

        # 3) Annotate with serializers (this logic remains the same)
        def annotate(subtree):
            for node_id, node in subtree.items():
                try:
                    container = self.get_container_func(node_id)
                except Exception:
                    container = None
                if container and hasattr(container, "serializers_map"):
                    serializers_map = (
                        container.get_serializers_map()
                        if hasattr(container, "get_serializers_map")
                        else container.serializers_map
                    )
                    hidden = getattr(
                        container.model_class, "_lex_hidden_serializers", set()
                    )
                    node["available_serializers"] = [
                        k for k in serializers_map.keys() if k not in hidden
                    ]
                    # Tell the frontend which key in ``available_serializers``
                    # holds the framework auto-generated serializer. Defaults
                    # to ``"default"``; resolves to the configured alias when
                    # the project overrides ``api_serializers["default"]`` and
                    # has set ``DEFAULT_SERIALIZER_NAME`` in ``lex_config.py``.
                    from lex.api.serializers import (
                        resolve_default_serializer_name,
                    )
                    node["default_serializer_name"] = (
                        resolve_default_serializer_name(serializers_map)
                    )

                # Annotate with per-model tab display name overrides from
                # ``lex_config.py``.
                from lex.core.config import get_tab_display_names_for_model
                tab_names = get_tab_display_names_for_model(node_id)
                if tab_names:
                    node["tab_display_names"] = tab_names
                children = node.get("children")
                if isinstance(children, dict):
                    annotate(children)

        annotate(structure)
        annotate(historical_models)

        return Response(
            {
                "modelHierarchy": structure,
                "historicalModels": historical_models,
            }
        )


class ModelStylingObtainView(APIView):
    http_method_names = ["get"]
    model_collection: ModelCollection = None
    permission_classes = [HasAPIKey | IsAuthenticated]

    def get(self, request, *args, **kwargs):
        user = request.user
        user_dependent_model_styling = self.model_collection.model_styling.copy()
        for key in user_dependent_model_styling.keys():
            # FIXME remove try-catch
            try:
                container = self.model_collection.get_container(key).model_class

                if hasattr(
                    container, "modification_restriction"
                ):  # FIXME change these ugly calls of hasattr
                    # FIXME: this is only set if there is an entry in @user_dependent_model_styling for the model
                    #   if this is not the case (which mostly holds), then the restrictions are not transfered to the
                    #   frontend --> fix this via own route for modification_restriction (which is better anyway)
                    user_dependent_model_styling[key][
                        "can_read_in_general"
                    ] = container.modification_restriction.can_read_in_general(
                        user, violations=None
                    )
                    user_dependent_model_styling[key][
                        "can_modify_in_general"
                    ] = container.modification_restriction.can_modify_in_general(
                        user, violations=None
                    )
                    user_dependent_model_styling[key][
                        "can_create_in_general"
                    ] = container.modification_restriction.can_create_in_general(
                        user, violations=None
                    )
            except KeyError:
                # happens if key not in container
                pass

        return Response(user_dependent_model_styling)


def render_html_report(report, user, request):
    """A report's HTML, giving it the request only if it asks for one.

    ``HTMLReport`` has only ever promised ``get_html(self, user)``, and projects
    subclass it, so the request cannot simply be passed to everyone. A report
    that needs more than the user -- the built-in ``Streamlit`` one needs the
    session's access token, or the dashboard it frames cannot authenticate --
    declares a second parameter, and gets it. Everything else is called exactly
    as before.

    The signature is inspected rather than guessed from a ``TypeError``, which
    would also swallow a genuine argument error raised *inside* ``get_html``.
    """
    try:
        accepts_request = len(safe_signature(report.get_html).parameters) > 1
    except (TypeError, ValueError):  # pragma: no cover - builtins/C callables
        accepts_request = False
    return report.get_html(user, request) if accepts_request else report.get_html(user)


class Overview(APIView):
    """GET api/htmlreport/<name>: render a registered HTMLReport.

    Signed-in users or API keys only; an unknown report answers 404.
    """

    http_method_names = ["get"]
    permission_classes = [HasAPIKey | IsAuthenticated]
    HTML_reports = None

    def get(self, request, *args, **kwargs):
        user = request.user
        class_name = kwargs["report_name"]
        html_report_class = (self.HTML_reports or {}).get(class_name)
        if html_report_class is None:
            return Response({"detail": "Not found."}, status=status.HTTP_404_NOT_FOUND)
        html = render_html_report(html_report_class(), user, request)
        response = Response(html)
        # A report's HTML is per-user by construction, and the built-in
        # Streamlit one now carries the caller's own access token so the frame
        # it builds can authenticate. Neither belongs in a shared cache, and a
        # response with no Cache-Control at all is one a browser may store
        # heuristically.
        response["Cache-Control"] = "no-store"
        return response
