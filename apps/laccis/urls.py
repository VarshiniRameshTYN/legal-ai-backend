from django.urls import path

from . import views


app_name = 'laccis'


urlpatterns = [
    # ── Root / health (public) ────────────────────────────────────────────────
    path('', views.RootView.as_view(), name='root'),
    path('health/', views.HealthView.as_view(), name='health'),

    # ── Auth ──────────────────────────────────────────────────────────────────
    path('auth/me/', views.MeView.as_view(), name='auth-me'),
    path('api/auth/login/', views.LegacyLoginView.as_view(), name='auth-login-410'),

    # ── Clients ───────────────────────────────────────────────────────────────
    path('api/clients/create/', views.CreateClientView.as_view(), name='clients-create'),
    path('api/clients/list/', views.ListClientsView.as_view(), name='clients-list'),
    path('api/clients/delete/<str:client_id>/', views.DeleteClientView.as_view(), name='clients-delete'),

    # ── Legal team ────────────────────────────────────────────────────────────
    path('api/legal/create/', views.CreateLegalTeamMemberView.as_view(), name='legal-create'),
    path('api/legal/list/', views.ListLegalTeamView.as_view(), name='legal-list'),
    path('api/legal/delete/<str:member_id>/', views.DeleteLegalTeamMemberView.as_view(), name='legal-delete'),

    # ── Documents ─────────────────────────────────────────────────────────────
    path('api/documents/upload/', views.UploadDocumentView.as_view(), name='documents-upload'),
    path('api/documents/list/', views.ListDocumentsView.as_view(), name='documents-list'),
    path('api/documents/stats/', views.DocumentStatsView.as_view(), name='documents-stats'),
    path('api/documents/risk-heatmap/', views.RiskHeatmapView.as_view(), name='documents-risk-heatmap'),
    path('api/documents/analysis/<str:document_id>/', views.DocumentAnalysisView.as_view(), name='documents-analysis'),
    path('api/documents/download/<str:document_id>/', views.DownloadDocumentView.as_view(), name='documents-download'),
    path('api/documents/approve/<str:document_id>/', views.ApproveDocumentView.as_view(), name='documents-approve'),
    path('api/documents/reject/<str:document_id>/', views.RejectDocumentView.as_view(), name='documents-reject'),
    path('api/documents/finalize/<str:document_id>/', views.FinalizeDocumentView.as_view(), name='documents-finalize'),
    path('api/documents/reprocess/<str:document_id>/', views.ReprocessDocumentView.as_view(), name='documents-reprocess'),

    # ── Document review / clauses ─────────────────────────────────────────────
    path('api/documents/review/<str:document_id>/', views.DocumentReviewView.as_view(), name='documents-review'),
    path('api/documents/review/<str:document_id>/edit/', views.EditClauseView.as_view(), name='documents-review-edit'),
    path('api/documents/review/<str:document_id>/comment/', views.CommentClauseView.as_view(), name='documents-review-comment'),
    path('api/documents/review/<str:document_id>/action/', views.ClauseActionView.as_view(), name='documents-review-action'),
    path('api/documents/review/<str:document_id>/thread/', views.CreateClauseCommentView.as_view(), name='documents-review-thread-add'),
    path('api/documents/review/<str:document_id>/thread/<str:comment_id>/', views.DeleteClauseCommentView.as_view(), name='documents-review-thread-delete'),
    path('api/documents/review/<str:document_id>/suggest/', views.CreateSuggestionView.as_view(), name='documents-review-suggest'),
    path('api/documents/review/<str:document_id>/suggestion-action/', views.SuggestionActionView.as_view(), name='documents-review-suggestion-action'),
    path('api/documents/review/<str:document_id>/ask-llm/', views.AskLLMView.as_view(), name='documents-review-ask-llm'),

    # ── Redline / Google Docs ─────────────────────────────────────────────────
    path('api/documents/download-redline/<str:document_id>/', views.DownloadRedlineView.as_view(), name='documents-download-redline'),
    path('api/documents/download-redline-docs/<str:document_id>/', views.DownloadRedlineDocsView.as_view(), name='documents-download-redline-docs'),
    path('api/documents/google-doc/<str:document_id>/', views.OpenInGoogleDocsView.as_view(), name='documents-google-doc'),
    path('api/documents/send-redline/<str:document_id>/', views.SendRedlineView.as_view(), name='documents-send-redline'),

    # ── Risk & obligation report (PDF, separate from the redline) ─────────────
    path('api/documents/report/<str:document_id>/', views.DownloadReportView.as_view(), name='documents-report'),

    # ── Document chat ─────────────────────────────────────────────────────────
    path('api/documents/chat/<str:document_id>/', views.DocumentChatView.as_view(), name='documents-chat'),

    # ── Messages ──────────────────────────────────────────────────────────────
    path('api/messages/send/', views.SendMessageView.as_view(), name='messages-send'),
    path('api/messages/list/<str:other_user_id>/', views.ListMessagesView.as_view(), name='messages-list'),

    # ── Contracts (shared with clients) ───────────────────────────────────────
    path('api/contracts/share-with-client/', views.ShareWithClientView.as_view(), name='contracts-share-with-client'),
    path('api/documents/share/', views.ShareExistingDocumentView.as_view(), name='documents-share'),
    path('api/contracts/from-legal/', views.ContractsFromLegalView.as_view(), name='contracts-from-legal'),
    path('api/contracts/all-shared/', views.AllSharedContractsView.as_view(), name='contracts-all-shared'),
    path('api/contracts/accept/<str:contract_id>/', views.AcceptContractView.as_view(), name='contracts-accept'),
    path('api/contracts/reject/<str:contract_id>/', views.RejectContractView.as_view(), name='contracts-reject'),
    path('api/contracts/accept-mandate/', views.AcceptMandateNdaView.as_view(), name='contracts-accept-mandate'),
    path('api/contracts/reject-mandate/', views.RejectMandateNdaView.as_view(), name='contracts-reject-mandate'),
    path('api/contracts/download/<str:contract_id>/', views.DownloadSharedContractView.as_view(), name='contracts-download'),
    path('api/contracts/google-doc/<str:contract_id>/', views.ContractGoogleDocView.as_view(), name='contracts-google-doc'),

    # ── Templates ─────────────────────────────────────────────────────────────
    path('api/templates/upload/', views.UploadTemplateView.as_view(), name='templates-upload'),
    path('api/templates/list/', views.ListTemplatesView.as_view(), name='templates-list'),
    path('api/templates/latest-nda/', views.LatestNdaTemplateView.as_view(), name='templates-latest-nda'),
    path('api/templates/analysis/<str:template_id>/', views.TemplateAnalysisView.as_view(), name='templates-analysis'),
    path('api/templates/download/<str:template_id>/', views.DownloadTemplateView.as_view(), name='templates-download'),

    # ── Activity log ──────────────────────────────────────────────────────────
    path('api/activity/list/', views.ListActivitiesView.as_view(), name='activity-list'),
]
