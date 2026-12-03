"""Tests for copilot knowledge documents."""
from django.test import TestCase

from .models import KnowledgeDoc


class KnowledgeDocModelTests(TestCase):
    """Tests for knowledge document storage."""

    def test_document_can_be_created_without_embedding_reference(self):
        document = KnowledgeDoc.objects.create(
            title="Water audit SOP",
            content="Inspect the pump and compare logs with estimated demand.",
        )

        self.assertEqual(document.embedding_ref, "")
        self.assertEqual(str(document), "Water audit SOP")

    def test_document_can_store_embedding_reference(self):
        document = KnowledgeDoc.objects.create(
            title="FAO-56 notes",
            content="ETc is calculated from crop coefficient and reference ET.",
            embedding_ref="faiss:doc-42",
        )

        self.assertEqual(document.embedding_ref, "faiss:doc-42")
