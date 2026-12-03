"""Tests for the configured language-model provider adapter."""
import json
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, TestCase, override_settings

from .providers import AnthropicProvider, ProviderError, get_provider


class AnthropicProviderTests(SimpleTestCase):
    @override_settings(
        ANTHROPIC_API_KEY="test-secret",
        ANTHROPIC_MODEL="test-model",
        ANTHROPIC_API_URL="https://example.test/messages",
        COPILOT_TIMEOUT_SECONDS=7,
        COPILOT_MAX_TOKENS=123,
    )
    @patch("apps.copilot.providers.urlopen")
    def test_sends_messages_and_read_tools_with_expected_auth_headers(self, mock_urlopen):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"content": []}'
        mock_urlopen.return_value = response
        provider = AnthropicProvider(system_prompt="Use safe tools")

        result = provider.chat([{"role": "user", "content": "Question"}], [{"name": "read_only"}])

        self.assertEqual(result, {"content": []})
        request = mock_urlopen.call_args.args[0]
        body = json.loads(request.data.decode("utf-8"))
        self.assertEqual(request.full_url, "https://example.test/messages")
        self.assertEqual(request.get_header("X-api-key"), "test-secret")
        self.assertEqual(request.get_header("Anthropic-version"), "2023-06-01")
        self.assertEqual(body["model"], "test-model")
        self.assertEqual(body["system"], "Use safe tools")
        self.assertEqual(body["tools"], [{"name": "read_only"}])
        self.assertEqual(mock_urlopen.call_args.kwargs["timeout"], 7)

    @override_settings(LLM_PROVIDER="anthropic", ANTHROPIC_API_KEY="")
    def test_provider_is_disabled_when_no_api_key_is_configured(self):
        self.assertIsNone(get_provider("system"))

    @override_settings(LLM_PROVIDER="unsupported", ANTHROPIC_API_KEY="")
    def test_unknown_provider_fails_without_exposing_secrets(self):
        with self.assertRaises(ProviderError):
            get_provider("system")


class SeedKnowledgeCommandTests(TestCase):
    def test_command_creates_starter_documents_and_preserves_existing_content(self):
        from django.core.management import call_command

        from .management.commands.seed_knowledge_docs import KNOWLEDGE
        from .models import KnowledgeDoc

        call_command("seed_knowledge_docs", verbosity=0)
        self.assertEqual(KnowledgeDoc.objects.count(), len(KNOWLEDGE))

        document = KnowledgeDoc.objects.get(title="Water audit estimates and limits")
        document.content = "Locally maintained guidance."
        document.save(update_fields=["content"])

        call_command("seed_knowledge_docs", verbosity=0)
        self.assertEqual(KnowledgeDoc.objects.count(), len(KNOWLEDGE))
        document.refresh_from_db()
        self.assertEqual(document.content, "Locally maintained guidance.")
