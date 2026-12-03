"""Provider-agnostic chat interface and Anthropic Messages API adapter."""
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.conf import settings


class ProviderError(RuntimeError):
    """Raised when a configured language-model provider cannot complete a call."""


class ChatProvider:
    """Interface implemented by language-model providers."""

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        raise NotImplementedError


class AnthropicProvider(ChatProvider):
    """Call the Anthropic Messages API with a tool allowlist."""

    def __init__(self, api_key: str | None = None, model: str | None = None, system_prompt: str = ""):
        self.api_key = api_key if api_key is not None else settings.ANTHROPIC_API_KEY
        self.model = model or settings.ANTHROPIC_MODEL
        self.system_prompt = system_prompt

    def chat(self, messages: list[dict], tools: list[dict]) -> dict:
        if not self.api_key:
            raise ProviderError("ANTHROPIC_API_KEY is not configured.")
        payload = json.dumps(
            {
                "model": self.model,
                "max_tokens": settings.COPILOT_MAX_TOKENS,
                "system": self.system_prompt,
                "messages": messages,
                "tools": tools,
            },
            ensure_ascii=False,
        ).encode("utf-8")
        request = Request(
            settings.ANTHROPIC_API_URL,
            data=payload,
            headers={
                "Content-Type": "application/json",
                "anthropic-version": "2023-06-01",
                "x-api-key": self.api_key,
            },
            method="POST",
        )
        try:
            with urlopen(request, timeout=settings.COPILOT_TIMEOUT_SECONDS) as response:
                return json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            raise ProviderError(f"Anthropic returned HTTP {exc.code}.") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise ProviderError("The language model could not be reached.") from exc
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderError("The language model returned an unreadable response.") from exc


PROVIDERS = {"anthropic": AnthropicProvider}


def get_provider(system_prompt: str) -> ChatProvider | None:
    """Construct the configured provider, or return None when keys are absent."""
    provider_name = settings.LLM_PROVIDER.strip().lower()
    if provider_name == "anthropic" and not settings.ANTHROPIC_API_KEY:
        return None
    provider_class = PROVIDERS.get(provider_name)
    if provider_class is None:
        raise ProviderError(f"Unknown LLM_PROVIDER: {provider_name}")
    return provider_class(system_prompt=system_prompt)
