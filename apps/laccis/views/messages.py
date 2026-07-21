"""laccis/views/messages.py — direct message endpoints."""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.identity_service import resolve_request_user
from apps.laccis.services.messaging_service import list_messages_between, send_message
from apps.laccis.utils.logger import logger


class SendMessageView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request):
        current_user = resolve_request_user(request)
        data = request.data or {}
        recipient_id = data.get("recipient_id")
        content = data.get("content")
        if not recipient_id or not content:
            return Response(
                {"error": "recipient_id and content required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            msg = send_message(current_user["user_id"], recipient_id, content, current_user["tenant_id"])
            return Response({"message": "Message sent", "data": msg})
        except Exception as exc:
            logger.error(f"send_message error: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


class ListMessagesView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def get(self, request, other_user_id: str):
        current_user = resolve_request_user(request)
        try:
            messages = list_messages_between(current_user["user_id"], other_user_id, current_user["tenant_id"])
            return Response({"messages": messages})
        except Exception as exc:
            logger.error(f"list_messages error: {exc}")
            return Response({"error": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
