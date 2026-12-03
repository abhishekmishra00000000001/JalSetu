"""Admin configuration for copilot knowledge documents."""
from django.contrib import admin

from .models import KnowledgeDoc


@admin.register(KnowledgeDoc)
class KnowledgeDocAdmin(admin.ModelAdmin):
    """Admin options for knowledge source documents."""

    list_display = ("title", "has_embedding",)
    search_fields = ("title", "content")
    ordering = ("title",)

    @admin.display(boolean=True, description="Indexed")
    def has_embedding(self, document: KnowledgeDoc) -> bool:
        """Return whether an embedding reference has been stored."""
        return bool(document.embedding_ref)
