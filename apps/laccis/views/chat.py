"""
laccis/views/chat.py — document-scoped conversational chat (LLM agent).

Ported from `/api/documents/chat/{document_id}` in the FastAPI source.
"""

from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission
from apps.laccis.services.identity_service import resolve_request_user
from apps.laccis.utils.logger import logger


class DocumentChatView(APIView):
    permission_classes = [IsAuthenticated, LaccisModulePermission]
    module_id = LACCIS_MODULE_ID

    def post(self, request, document_id: str):
        current_user = resolve_request_user(request)
        data = request.data or {}
        user_message = data.get("message")
        if not user_message:
            return Response({"error": "message required"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            # Lazy import — langchain + LLM SDKs should not load on every request
            # that doesn't use them.
            from apps.laccis.ai.llm.document_agent import chat_with_document

            session_id = f"session_{current_user['user_id']}_{document_id}"
            response = chat_with_document(
                document_id=document_id,
                user_message=user_message,
                session_id=session_id,
                tenant_id=current_user["tenant_id"],
            )
            return Response({"response": response})
        except Exception as exc:
            logger.error(f"document_chat error: {exc}")
            return Response({"error": f"Chat Agent error: {exc}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
