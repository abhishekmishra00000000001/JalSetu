"""API route definitions."""
from django.urls import path

from .views import SchemeScheduleView


urlpatterns = [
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
