"""API route definitions."""
from django.urls import include, path
from rest_framework.routers import DefaultRouter
from apps.copilot.api import CopilotChatView, CopilotReportView
from apps.messaging.api import InboundMessageView, MessageListView, OperatorSimulatorView

from .views import (
    AlertListView,
    AlertResolveView,
    DashboardSummaryView,
    DistrictViewSet,
    PumpLogViewSet,
    SchemeScheduleView,
    SchemeViewSet,
    SchemeWaterBalanceView,
    SessionView,
    csrf_cookie,
)

router = DefaultRouter()
router.register("districts", DistrictViewSet, basename="district")
router.register("schemes", SchemeViewSet, basename="scheme")
router.register("pump-logs", PumpLogViewSet, basename="pump-log")


urlpatterns = [
    path("auth/csrf/", csrf_cookie, name="auth-csrf"),
    path("auth/session/", SessionView.as_view(), name="auth-session"),
    path("messaging/inbound/", InboundMessageView.as_view(), name="messaging-inbound"),
    path("messaging/simulate/", OperatorSimulatorView.as_view(), name="messaging-simulate"),
    path("messaging/outbox/", MessageListView.as_view(), name="messaging-outbox"),
    path("copilot/chat/", CopilotChatView.as_view(), name="copilot-chat"),
    path("copilot/report/", CopilotReportView.as_view(), name="copilot-report"),
    path("", include(router.urls)),
    path("alerts/", AlertListView.as_view(), name="alert-list"),
    path("alerts/<int:alert_id>/resolve/", AlertResolveView.as_view(), name="alert-resolve"),
    path(
        "dashboard/summary/",
        DashboardSummaryView.as_view(),
        name="dashboard-summary",
    ),
    path(
        "schemes/<int:scheme_id>/water-balance/",
        SchemeWaterBalanceView.as_view(),
        name="scheme-water-balance",
    ),
    path(
        "schemes/<int:scheme_id>/schedule/",
        SchemeScheduleView.as_view(),
        name="scheme-schedule",
    ),
    path(
        "schemes/<int:scheme_id>/schedule/generate/",
        SchemeScheduleView.as_view(),
        name="scheme-schedule-generate",
    ),
]
