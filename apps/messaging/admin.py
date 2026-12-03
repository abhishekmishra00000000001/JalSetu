"""Admin configuration for operator messages."""
from django.contrib import admin

from .models import Message


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    """Admin options for incoming and outgoing messages."""

    list_display = ("direction", "phone", "channel", "status", "created_at")
    list_filter = ("direction", "channel", "status")
    search_fields = ("phone", "body")
    date_hierarchy = "created_at"
    ordering = ("-created_at",)
