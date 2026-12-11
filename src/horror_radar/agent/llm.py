"""One OpenAI-compatible chat client (Ollama locally). Adapted from football-analyst."""

from __future__ import annotations

import json
import os
import time
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import httpx

MODELS_FILE = Path(__file__).resolve().parents[3] / "models.toml"


@dataclass
class Profile:
    name: str
    base_url: str
    model: str
    api_key_env: str = ""
    extra_body: dict = field(default_factory=dict)
    temperature: float = 0.0
    context_window: int = 0
    timeout_s: float = 240.0


def load_profile(name: str | None = None, path: Path = MODELS_FILE) -> Profile:
    cfg = tomllib.loads(path.read_text())
    name = name or os.environ.get("HR_PROFILE") or cfg["default"]
    if name not in cfg["profiles"]:
        raise SystemExit(f"No profile '{name}'. Available: {', '.join(cfg['profiles'])}")
    return Profile(name=name, **cfg["profiles"][name])


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict


@dataclass
class Reply:
    content: str
    tool_calls: list[ToolCall]
    raw_message: dict
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0.0


class LLMError(Exception):
    """The model did not answer (timeout, server down, API error)."""


class LLM:
    def __init__(self, profile: Profile):
        self.profile = profile
        headers = {}
        if profile.api_key_env:
            key = os.environ.get(profile.api_key_env)
            if not key:
                raise SystemExit(f"Missing environment variable {profile.api_key_env}")
            headers["Authorization"] = f"Bearer {key}"
        self.http = httpx.Client(
            base_url=profile.base_url, headers=headers, timeout=profile.timeout_s
        )

    def chat(self, messages: list[dict], tools: list[dict] | None = None) -> Reply:
        body: dict = {
            "model": self.profile.model,
            "messages": messages,
            "temperature": self.profile.temperature,
            **self.profile.extra_body,
        }
        if tools:
            body["tools"] = tools
        start = time.perf_counter()
        try:
            resp = self.http.post("/chat/completions", json=body)
            resp.raise_for_status()
        except httpx.TimeoutException as e:
            raise LLMError(f"No answer within {self.profile.timeout_s:.0f} s") from e
        except httpx.HTTPError as e:
            raise LLMError(f"Error calling {self.profile.model}: {e}") from e
        data = resp.json()
        msg = data["choices"][0]["message"]
        calls = []
        for tc in msg.get("tool_calls") or []:
            args = tc["function"].get("arguments") or "{}"
            try:
                parsed = json.loads(args) if isinstance(args, str) else args
            except json.JSONDecodeError:
                parsed = {"_invalid_json": args}
            calls.append(ToolCall(tc["id"], tc["function"]["name"], parsed))
        usage = data.get("usage") or {}
        raw = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            raw["tool_calls"] = msg["tool_calls"]
        return Reply(
            content=msg.get("content") or "",
            tool_calls=calls,
            raw_message=raw,
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            latency_ms=(time.perf_counter() - start) * 1000,
        )
