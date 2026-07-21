from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.laccis.permissions import LACCIS_MODULE_ID, LaccisModulePermission

from .activity import ListActivitiesView
from .auth import LegacyLoginView, MeView
from .chat import DocumentChatView
from .clauses import (
    AskLLMView,
    ClauseActionView,
    CommentClauseView,
    CreateClauseCommentView,
    CreateSuggestionView,
    DeleteClauseCommentView,
    DocumentReviewView,
    EditClauseView,
    SuggestionActionView,
)
from .clients import CreateClientView, DeleteClientView, ListClientsView
from .dashboard import RiskHeatmapView
from .contracts import (
    AcceptContractView,
    AcceptMandateNdaView,
    AllSharedContractsView,
    ContractGoogleDocView,
    ContractsFromLegalView,
    DownloadSharedContractView,
    RejectContractView,
    RejectMandateNdaView,
    ShareExistingDocumentView,
    ShareWithClientView,
)
from .documents import (
    ApproveDocumentView,
    DocumentAnalysisView,
    DocumentStatsView,
    DownloadDocumentView,
    FinalizeDocumentView,
    ListDocumentsView,
    RejectDocumentView,
    ReprocessDocumentView,
    UploadDocumentView,
)
from .legal_team import (
    CreateLegalTeamMemberView,
    DeleteLegalTeamMemberView,
    ListLegalTeamView,
)
from .messages import ListMessagesView, SendMessageView
from .report import DownloadReportView
from .redline import (
    DownloadRedlineDocsView,
    DownloadRedlineView,
    OpenInGoogleDocsView,
    SendRedlineView,
)
from .templates import (
    DownloadTemplateView,
    LatestNdaTemplateView,
    ListTemplatesView,
    TemplateAnalysisView,
    UploadTemplateView,
)


class HealthView(APIView):
    """Public liveness probe — matches FastAPI behaviour (no auth required)."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({'status': 'ok', 'module': LACCIS_MODULE_ID})


class RootView(APIView):
    """GET / — parity with the FastAPI root."""
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"message": "LACCIS API is running", "version": "1.0.0"})


__all__ = [
    'LACCIS_MODULE_ID',
    'LaccisModulePermission',
    'HealthView',
    'RootView',
    # auth
    'MeView',
    'LegacyLoginView',
    # clients / legal team
    'CreateClientView',
    'ListClientsView',
    'DeleteClientView',
    'CreateLegalTeamMemberView',
    'ListLegalTeamView',
    'DeleteLegalTeamMemberView',
    # documents
    'UploadDocumentView',
    'DocumentAnalysisView',
    'DownloadDocumentView',
    'ApproveDocumentView',
    'RejectDocumentView',
    'ListDocumentsView',
    'FinalizeDocumentView',
    'DocumentStatsView',
    'ReprocessDocumentView',
    # dashboard
    'RiskHeatmapView',
    # clauses / review
    'EditClauseView',
    'CommentClauseView',
    'CreateClauseCommentView',
    'DeleteClauseCommentView',
    'ClauseActionView',
    'CreateSuggestionView',
    'SuggestionActionView',
    'DocumentReviewView',
    'AskLLMView',
    # redline / google docs
    'DownloadRedlineView',
    'DownloadRedlineDocsView',
    'OpenInGoogleDocsView',
    'SendRedlineView',
    # report
    'DownloadReportView',
    # contracts
    'ShareWithClientView',
    'ShareExistingDocumentView',
    'ContractsFromLegalView',
    'AllSharedContractsView',
    'AcceptContractView',
    'RejectContractView',
    'AcceptMandateNdaView',
    'RejectMandateNdaView',
    'DownloadSharedContractView',
    'ContractGoogleDocView',
    # templates
    'UploadTemplateView',
    'TemplateAnalysisView',
    'DownloadTemplateView',
    'ListTemplatesView',
    'LatestNdaTemplateView',
    # messages / activity / chat
    'SendMessageView',
    'ListMessagesView',
    'ListActivitiesView',
    'DocumentChatView',
]
