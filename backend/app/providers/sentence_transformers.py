from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import perf_counter
from typing import Protocol, cast

from app.providers.embeddings import (
    EmbeddingBusy,
    EmbeddingFailure,
    EmbeddingSession,
    EmbeddingUnavailable,
)
from app.schemas.retrieval import EmbeddingModelInfo

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
MODEL_CACHE = Path(__file__).resolve().parents[3] / "model_cache"
MODEL_FILES = (
    "1_Pooling/config.json",
    "config.json",
    "config_sentence_transformers.json",
    "model.safetensors",
    "modules.json",
    "sentence_bert_config.json",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
    "vocab.txt",
)
UNAVAILABLE = (
    "Local embedding model unavailable. Install the locked embeddings extra and run "
    "python -m app.providers.sentence_transformers --prepare from backend. "
    "If already prepared, check that the host permits the native CPU dependencies."
)


class _Encoded(Protocol):
    def tolist(self) -> list[list[float]]: ...


class _SentenceTransformer(Protocol):
    max_seq_length: int

    def tokenizer(
        self, text: str, *, add_special_tokens: bool, truncation: bool, verbose: bool
    ) -> dict[str, list[int]]: ...

    def get_sentence_embedding_dimension(self) -> int | None: ...

    def encode(
        self,
        sentences: list[str],
        *,
        batch_size: int,
        show_progress_bar: bool,
        normalize_embeddings: bool,
    ) -> _Encoded: ...


def _snapshot(cache: Path, *, prepare: bool) -> Path:
    hub = import_module("huggingface_hub")
    path = Path(
        hub.snapshot_download(
            repo_id=MODEL_ID,
            revision=MODEL_REVISION,
            cache_dir=cache,
            endpoint="https://huggingface.co",
            allow_patterns=list(MODEL_FILES),
            local_files_only=not prepare,
            token=False,
            max_workers=2,
        )
    )
    if path.name != MODEL_REVISION or any(not (path / name).is_file() for name in MODEL_FILES):
        raise EmbeddingUnavailable(UNAVAILABLE)
    return path


class MiniLMModel:
    def __init__(self, cache: Path, concurrency: int) -> None:
        self._use = Lock()
        try:
            path = _snapshot(cache, prepare=False)
            library = import_module("sentence_transformers")
            self._model = cast(
                _SentenceTransformer,
                library.SentenceTransformer(
                    str(path),
                    device="cpu",
                    local_files_only=True,
                    trust_remote_code=False,
                    model_kwargs={"use_safetensors": True},
                ),
            )
            dimensions = self._model.get_sentence_embedding_dimension()
            sequence_length = self._model.max_seq_length
            if dimensions != 384 or sequence_length != 256:
                raise ValueError("Unexpected dimensions or input limit for the pinned model")
            self.info = EmbeddingModelInfo(
                model_id=MODEL_ID,
                revision=MODEL_REVISION,
                library_version=version("sentence-transformers"),
                transformers_version=version("transformers"),
                torch_version=version("torch"),
                dimensions=dimensions,
                max_input_tokens=sequence_length,
                max_concurrent_inferences=1,
                max_concurrent_sessions=concurrency,
                device="cpu",
            )
        except Exception as exc:
            # Optional packages may fail at import time, including native DLL initialization.
            raise EmbeddingUnavailable(UNAVAILABLE) from exc

    def token_count(self, text: str) -> int:
        try:
            # The pinned Sentence Transformers module strips whitespace before tokenization.
            # Fast tokenizers temporarily configure padding and truncation in place.
            with self._use:
                return len(
                    self._model.tokenizer(
                        text.strip(), add_special_tokens=True, truncation=False, verbose=False
                    )["input_ids"]
                )
        except Exception as exc:
            raise EmbeddingFailure("The local embedding tokenizer failed") from exc

    def encode_query(self, text: str) -> Sequence[float]:
        return self.encode_documents([text])[0]

    def encode_documents(self, texts: Sequence[str]) -> Sequence[Sequence[float]]:
        if not texts:
            return []
        try:
            with self._use:
                return self._model.encode(
                    list(texts),
                    batch_size=len(texts),
                    show_progress_bar=False,
                    normalize_embeddings=False,
                ).tolist()
        except Exception as exc:
            raise EmbeddingFailure("Local embedding inference failed") from exc


class SentenceTransformerProvider:
    def __init__(self, *, cache: Path = MODEL_CACHE, concurrency: int = 1) -> None:
        self.cache = cache
        self.concurrency = concurrency
        self._slots = BoundedSemaphore(concurrency)
        self._initialization = Lock()
        self._model: MiniLMModel | None = None

    @contextmanager
    def session(self) -> Iterator[EmbeddingSession]:
        if not self._slots.acquire(blocking=False):
            raise EmbeddingBusy("Local embedding capacity is busy. Retry the request later.")
        try:
            with self._initialization:
                started = perf_counter()
                was_loaded = self._model is not None
                if self._model is None:
                    self._model = MiniLMModel(self.cache, self.concurrency)
                initialization_ms = 0 if was_loaded else (perf_counter() - started) * 1000
            yield EmbeddingSession(self._model, was_loaded, initialization_ms)
        finally:
            self._slots.release()


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Prepare the pinned local MiniLM model.")
    parser.add_argument("--prepare", action="store_true", required=True)
    parser.parse_args()
    try:
        _snapshot(MODEL_CACHE, prepare=True)
    except Exception as exc:
        parser.exit(
            1,
            f"Model preparation failed ({type(exc).__name__}) for {MODEL_ID} "
            f"at {MODEL_REVISION}. Check locked extras, network and cache permissions.\n",
        )
    print(f"Prepared {MODEL_ID} at {MODEL_REVISION} in the local model cache.")


if __name__ == "__main__":
    main()
