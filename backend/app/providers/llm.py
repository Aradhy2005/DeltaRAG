import http.client
import json
import re
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic
from typing import Literal, Protocol, Self
from urllib.parse import urlsplit

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.ingestion.exceptions import RepositoryError
from app.schemas.verification import LLMMetadata


class LLMUnavailable(RepositoryError):
    pass


class LLMFailure(RepositoryError):
    pass


class LLMTimeout(RepositoryError):
    pass


class LLMLimit(RepositoryError):
    pass


class LLMSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="DELTARAG_LLM_", hide_input_in_errors=True)

    provider: Literal["disabled", "ollama"] = "disabled"
    model: str = Field(default="", max_length=128)
    endpoint: str = "http://127.0.0.1:11434"
    allow_external: bool = False
    timeout_seconds: float = Field(default=25, gt=0, le=120)
    retries: int = Field(default=1, ge=0, le=2)
    max_input_tokens: int = Field(default=8192, ge=1024, le=16384)
    max_output_tokens: int = Field(default=512, ge=64, le=2048)
    max_calls: int = Field(default=36, ge=1, le=120)
    max_claims_per_chunk: int = Field(default=3, ge=1, le=8)
    max_candidates: int = Field(default=12, ge=1, le=32)
    max_duration_seconds: float = Field(default=180, gt=0, le=900)
    concurrency: int = Field(default=1, ge=1, le=4)

    @model_validator(mode="after")
    def validate_local_provider(self) -> Self:
        if self.allow_external:
            raise ValueError("This provider only supports local inference")
        try:
            endpoint = urlsplit(self.endpoint)
            valid = endpoint.port is None or 0 < endpoint.port <= 65535
        except ValueError:
            valid = False
        if not valid or (
            endpoint.scheme != "http"
            or endpoint.hostname not in {"127.0.0.1", "::1"}
            or endpoint.path not in {"", "/"}
            or endpoint.username is not None
            or endpoint.password is not None
            or endpoint.query
            or endpoint.fragment
        ):
            raise ValueError("The Ollama endpoint must be a loopback HTTP origin")
        if self.provider == "ollama" and (
            not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:/-]*:[A-Za-z0-9_.-]+", self.model)
            or "cloud" in self.model.casefold()
        ):
            raise ValueError("Configure an explicit local Ollama model tag")
        return self


@dataclass(frozen=True)
class Generation:
    text: str
    input_tokens: int | None
    output_tokens: int | None


class LLMProvider(Protocol):
    def ready(self, deadline: float) -> LLMMetadata: ...

    def generate(
        self,
        system: str,
        data: dict[str, object],
        schema: dict[str, object],
        deadline: float,
        consume_call: Callable[[], None],
    ) -> Generation: ...


class _RetryableHTTP(Exception):
    pass


class OllamaProvider:
    def __init__(self, settings: LLMSettings) -> None:
        self.settings = settings

    def _request(
        self, path: str, body: bytes | None, deadline: float, max_bytes: int
    ) -> dict[str, object]:
        endpoint = urlsplit(self.settings.endpoint)
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise LLMTimeout("The verification deadline was reached")
        request_deadline = monotonic() + min(self.settings.timeout_seconds, remaining)
        connection = http.client.HTTPConnection(
            endpoint.hostname or "127.0.0.1",
            endpoint.port,
            timeout=min(self.settings.timeout_seconds, remaining),
        )
        try:
            connection.request(
                "POST" if body is not None else "GET",
                path,
                body,
                headers={"Content-Type": "application/json"},
            )
            response = connection.getresponse()
            if response.status == 404:
                raise LLMUnavailable("The configured local model is unavailable")
            if response.status in {408, 429, 500, 502, 503, 504}:
                raise _RetryableHTTP
            if response.status != 200:
                raise LLMFailure("The local inference endpoint rejected the request")
            raw = bytearray()
            while len(raw) <= max_bytes:
                remaining = request_deadline - monotonic()
                if remaining <= 0:
                    raise LLMTimeout("The local model response exceeded its deadline")
                if connection.sock is not None:
                    connection.sock.settimeout(remaining)
                part = response.read1(min(8192, max_bytes + 1 - len(raw)))
                if not part:
                    break
                raw.extend(part)
            if len(raw) > max_bytes:
                raise LLMLimit("The model response exceeds its transport byte limit")
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise LLMFailure("The local inference response must be a JSON object")
            return value
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise LLMFailure("The local inference endpoint returned invalid JSON") from exc
        finally:
            connection.close()

    def ready(self, deadline: float) -> LLMMetadata:
        s = self.settings
        if s.provider == "disabled":
            raise LLMUnavailable(
                "Verification requires an explicitly configured local Ollama model"
            )
        try:
            response = self._request("/api/tags", None, deadline, 512 * 1024)
        except (OSError, http.client.HTTPException, _RetryableHTTP) as exc:
            raise LLMUnavailable("The local Ollama service is unavailable") from exc
        models = response.get("models")
        if isinstance(models, list):
            for entry in models:
                if not isinstance(entry, dict) or entry.get("name") != s.model:
                    continue
                digest, details, size = entry.get("digest"), entry.get("details"), entry.get("size")
                if (
                    isinstance(digest, str)
                    and re.fullmatch(r"(?:sha256:)?[0-9a-f]{64}", digest)
                    and isinstance(details, dict)
                    and details.get("format") == "gguf"
                    and type(size) is int
                    and size > 0
                    and not entry.get("remote_model")
                    and not entry.get("remote_host")
                ):
                    return LLMMetadata(
                        provider=s.provider,
                        model=s.model,
                        revision=digest,
                        temperature=0,
                        max_input_tokens=s.max_input_tokens,
                        max_output_tokens=s.max_output_tokens,
                        timeout_seconds=s.timeout_seconds,
                        retries=s.retries,
                    )
        raise LLMUnavailable("Prepare the configured local GGUF model before verification")

    def generate(
        self,
        system: str,
        data: dict[str, object],
        schema: dict[str, object],
        deadline: float,
        consume_call: Callable[[], None],
    ) -> Generation:
        s = self.settings
        text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        prompt_bytes = len(system.encode()) + len(text.encode()) + len(json.dumps(schema).encode())
        if prompt_bytes + 256 > s.max_input_tokens:
            raise LLMLimit("The serialized prompt exceeds the conservative input token budget")
        body = json.dumps(
            {
                "model": s.model,
                "stream": False,
                "think": False,
                "format": schema,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": text},
                ],
                "options": {
                    "temperature": 0,
                    "seed": 0,
                    "num_ctx": s.max_input_tokens + s.max_output_tokens,
                    "num_predict": s.max_output_tokens,
                },
            },
            ensure_ascii=False,
        ).encode()
        for attempt in range(s.retries + 1):
            if monotonic() >= deadline:
                raise LLMTimeout("The verification deadline was reached")
            consume_call()
            try:
                response = self._request("/api/chat", body, deadline, 512 * 1024)
            except (OSError, http.client.HTTPException, _RetryableHTTP) as exc:
                if attempt < s.retries:
                    continue
                if isinstance(exc, TimeoutError):
                    raise LLMTimeout("Local model inference timed out") from exc
                raise LLMFailure("Local model inference failed after the bounded attempts") from exc
            message = response.get("message")
            if (
                response.get("done") is not True
                or response.get("done_reason") == "length"
                or not isinstance(message, dict)
                or not isinstance(message.get("content"), str)
                or message.get("tool_calls")
                or response.get("model") != s.model
            ):
                raise LLMFailure("The local model returned an incomplete or unsupported response")
            content = message["content"]
            inputs, outputs = response.get("prompt_eval_count"), response.get("eval_count")
            input_tokens = inputs if type(inputs) is int and inputs >= 0 else None
            output_tokens = outputs if type(outputs) is int and outputs >= 0 else None
            if (
                (input_tokens is not None and input_tokens > s.max_input_tokens)
                or (output_tokens is not None and output_tokens > s.max_output_tokens)
                or len(content.encode()) > 16 * s.max_output_tokens
            ):
                raise LLMLimit("The observed model response exceeded its token or byte budget")
            return Generation(content, input_tokens, output_tokens)
        raise AssertionError("Unreachable retry state")
