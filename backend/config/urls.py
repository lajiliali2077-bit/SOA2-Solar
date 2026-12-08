from django.contrib import admin
from django.urls import include, path
from django.views.decorators.csrf import csrf_exempt
from rest_framework_simplejwt.views import TokenRefreshView
from strawberry.django.views import GraphQLView

from tunisovereign_core.api_rest import DarjaIntentStatusView, DarjaIntentView, LoginView, RegisterView, router
from tunisovereign_core.schema_graphql import schema
from tunisovereign_core.sse_realtime import sse_events_view

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/register/", RegisterView.as_view(), name="auth-register"),
    path("api/auth/login/", LoginView.as_view(), name="auth-login"),
    path("api/auth/refresh/", TokenRefreshView.as_view(), name="auth-refresh"),
    path("api/v1/darja-intent/", DarjaIntentView.as_view(), name="darja-intent"),
    path("api/v1/darja-intent/<str:request_id>/", DarjaIntentStatusView.as_view(), name="darja-intent-status"),
    path("api/v1/", include(router.urls)),
    path("api/v1/stream/events/", sse_events_view, name="sse-events"),
    path("graphql/", csrf_exempt(GraphQLView.as_view(schema=schema))),
]