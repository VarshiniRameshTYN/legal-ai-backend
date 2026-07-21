from django.contrib import admin
from django.urls import path, include
from drf_yasg.views import get_schema_view
from drf_yasg import openapi
from rest_framework import permissions

schema_view = get_schema_view(
    openapi.Info(
        title="Legal AI Backend API",
        default_version='v1',
        description="Standalone API for LACCIS Contract Lifecycle Management",
        contact=openapi.Contact(email="support@theyellownetwork.com"),
    ),
    public=True,
    permission_classes=(permissions.AllowAny,),
)

urlpatterns = [
    path('health/', lambda request: JsonResponse({"status": "ok"})),
    path('admin/', admin.site.urls),
    
    # Auth endpoints
    path('api/auth/login/', include('rest_framework.urls', namespace='rest_framework')),

    # LACCIS app
    path('api/modules/laccis/', include('apps.laccis.urls', namespace='laccis')),
    
    # Swagger
    path('api/docs/', schema_view.with_ui('swagger', cache_timeout=0), name='swagger-ui'),
]
