"""laccis/views/activity.py — activity log readout."""

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.activity_service import list_activities
from apps.laccis.services.identity_service import resolve_request_user


class ListActivitiesView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request):
        current_user = resolve_request_user(request)
        client_id = request.query_params.get("client_id")
        activities = list_activities(
            role=current_user["role"],
            user_id=current_user["user_id"],
            client_id=client_id,
            tenant_id=current_user["tenant_id"],
        )
        return Response({"activities": activities})
