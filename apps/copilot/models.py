"""Knowledge documents for the irrigation copilot."""
from django.db import models


class KnowledgeDoc(models.Model):
    """A source document that can be indexed for copilot retrieval."""

    title = models.CharField(max_length=200, db_index=True)
    content = models.TextField()
    embedding_ref = models.CharField(max_length=255, blank=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title
