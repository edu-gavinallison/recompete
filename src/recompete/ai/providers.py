"""One small interface over the AI models someone can use: Claude, or Ollama on this computer."""

from __future__ import annotations

import ipaddress
import json
import os
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from urllib.parse import urlsplit

import httpx


class AIError(Exception):
    """Something the person can act on, in plain words."""


@dataclass(frozen=True)
class Model:
    id: str  # "claude:..." or "ollama:..."
    label: str
    local: bool  # the text stays on this computer
    max_chars: int  # how much source text to send
    # Dollars per million tokens. Zero for local models.
    input_price: float = 0
    output_price: float = 0
    host: str = ""  # who runs it, when Ollama passes the text on to another computer

    @property
    def ollama(self) -> bool:
        return self.id.startswith("ollama:")

    def public(self) -> dict:
        return asdict(self)


# Price checked against Anthropic's model list, December 2026.
CLAUDE = Model("claude:claude-opus-5-6", "Claude Opus 5.6", False, 120_000, 4, 20)
# For choosing from a long list, which a small model does well enough. Its price goes up past
# 100,000 tokens, and max_chars keeps well below that.
CLAUDE_SMALL = Model("claude:claude-haiku-5-5", "Claude Haiku 5.5", False, 120_000, 0.1, 0.5)


def ollama_address() -> str:
    """Where Ollama answers, reading OLLAMA_HOST the way Ollama does."""
    given = os.environ.get("OLLAMA_HOST", "").strip()
    scheme, found, rest = given.partition("://")
    port = {"http": 80, "https": 443}.get(scheme, 11434) if found else 11434
    if not found:
        scheme, rest = "http", given
    place, slash, path = rest.partition("/")
    if place.count(":") > 1 and not place.startswith("["):
        place = f"[{place}]"  # a bare IPv6 address
    try:
        parts = urlsplit(f"//{place}")
        host, port = parts.hostname or "127.0.0.1", parts.port or port
    except ValueError:
        host = "127.0.0.1"
    # These mean "every address" to a server, and nothing to a client.
    host = {"0.0.0.0": "127.0.0.1", "::": "::1"}.get(host, host)
    host = f"[{host}]" if ":" in host else host
    return f"{scheme}://{host}:{port}{(slash + path).rstrip('/')}"


def _is_this_computer(host: str) -> bool:
    try:
        return host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _direct() -> bool:
    """Whether to skip proxy settings: text for this computer must not pass through another."""
    return _is_this_computer(urlsplit(ollama_address()).hostname or "")


def _runs_elsewhere(entry: dict) -> str:
    """Who gets the text, or "" when the model runs on this computer."""
    if remote := entry.get("remote_host") or "":
        return urlsplit(remote).hostname or remote
    if entry.get("remote_model") or entry["name"].endswith(("-cloud", ":cloud")):
        return "Ollama's cloud"
    server = urlsplit(ollama_address()).hostname or ""
    return "" if _is_this_computer(server) else server


def claude_ready() -> bool:
    """Whether a Claude sign-in or key is set up. Never reads or stores the key itself."""
    import anthropic

    try:
        client = anthropic.Anthropic()
    except (anthropic.AnthropicError, ValueError, OSError):
        return False
    return bool(client.api_key or client.auth_token or client.credentials)


def ollama_models() -> list[Model]:
    try:
        answer = (
            httpx.get(f"{ollama_address()}/api/tags", timeout=2, trust_env=not _direct())
            .raise_for_status()
            .json()
        )
    except (httpx.HTTPError, ValueError):
        return []
    listed = answer.get("models") if isinstance(answer, dict) else None
    usable = [m for m in listed or [] if isinstance(m, dict) and isinstance(m.get("name"), str)]
    models = sorted(usable, key=lambda m: -(m.get("size") or 0))
    return [
        Model(f"ollama:{m['name']}", m["name"], not host, 24_000, host=host)
        for m in models
        for host in [_runs_elsewhere(m)]
        if "bert"
        not in ((m.get("details") or {}).get("family") or "")  # search-only models can't write
    ]


def available() -> dict:
    claude, local = claude_ready(), ollama_models()
    return {
        "models": [m.public() for m in ([CLAUDE] if claude else []) + local],
        "choosers": [m.public() for m in ([CLAUDE_SMALL] if claude else []) + local],
        "claude": claude,
        "ollama": bool(local),
    }


def find(model_id: str) -> Model:
    for model in (CLAUDE, CLAUDE_SMALL):
        if model.id == model_id:
            return model
    for model in ollama_models():
        if model.id == model_id:
            return model
    raise AIError("That model isn't available. Check that Ollama is running.")


def ask(model: Model, system: str, prompt: str, schema: dict) -> dict:
    """Ask for JSON that fits the schema. The model gets no tools and no other access."""
    text = (_ollama if model.ollama else _claude)(model, system, prompt, schema)
    try:
        answer = json.loads(text)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        raise AIError(f"{model.label} gave an answer that couldn't be used. Try again.")
    return answer


def _without_limits(schema):
    """Claude doesn't accept maxItems, so the limit becomes a description instead."""
    if isinstance(schema, list):
        return [_without_limits(s) for s in schema]
    if not isinstance(schema, dict):
        return schema
    changed = {k: _without_limits(v) for k, v in schema.items() if k != "maxItems"}
    if "maxItems" in schema:
        changed["description"] = f"At most {schema['maxItems']}"
    return changed


@contextmanager
def explained() -> Iterator[None]:
    """Turn Claude's errors into something the person can act on."""
    import anthropic

    try:
        yield
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError):
        raise AIError("Claude didn't accept your sign-in or key. Set it up again.") from None
    except anthropic.RateLimitError:
        raise AIError("Claude is rate limited right now. Try again in a minute.") from None
    except anthropic.APIStatusError as err:
        if "credit balance" in str(err).lower():
            raise AIError("Your Claude account has no API credit left.") from None
        raise AIError(f"Claude returned an error ({err.status_code}). Try again later.") from None
    except anthropic.APIConnectionError:
        raise AIError("Couldn't reach Claude. Check your internet connection.") from None
    except anthropic.AnthropicError:
        raise AIError("Claude isn't set up on this computer yet.") from None


def _claude(model: Model, system: str, prompt: str, schema: dict) -> str:
    import anthropic

    # If a safety filter declines the request, Anthropic retries on another model. Haiku has none.
    retries = model != CLAUDE_SMALL
    with (
        explained(),
        anthropic.Anthropic().beta.messages.stream(
            model=model.id.removeprefix("claude:"),
            max_tokens=16_000,
            betas=["server-side-fallback-2026-07-01"] if retries else anthropic.omit,
            fallbacks="default" if retries else anthropic.omit,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": _without_limits(schema)},
            },
        ) as stream,
    ):
        message = stream.get_final_message()
    if message.stop_reason != "end_turn":
        raise AIError("Claude didn't finish its answer. Try again.")
    return next((b.text for b in reversed(message.content) if b.type == "text"), "")


def _ollama(model: Model, system: str, prompt: str, schema: dict) -> str:
    try:
        response = httpx.post(
            f"{ollama_address()}/api/chat",
            timeout=httpx.Timeout(600, connect=5),
            trust_env=not _direct(),
            json={
                "model": model.id.removeprefix("ollama:"),
                "stream": False,
                "think": False,
                "format": schema,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0, "num_ctx": 12_288, "num_predict": 3_000},
            },
        )
        answer = response.json()
    except (httpx.HTTPError, ValueError):
        raise AIError("Ollama stopped answering. Check that it is running.") from None
    answer = answer if isinstance(answer, dict) else {}
    if response.is_error or not isinstance(answer.get("message"), dict):
        reason = answer.get("error") or "no reason given"
        raise AIError(f"Ollama couldn't run {model.label}: {reason}")
    # Some thinking models put a formatted answer in the thinking field.
    message = answer["message"]
    return message.get("content") or message.get("thinking") or ""
