from collections.abc import Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Protocol

from app.ingestion.exceptions import RepositoryError
from app.schemas.retrieval import EmbeddingModelInfo


class EmbeddingUnavailable(RepositoryError):
    pass


class EmbeddingBusy(RepositoryError):
    pass


class EmbeddingFailure(RepositoryError):
    pass


class EmbeddingInputError(RepositoryError):
    pass


class EmbeddingModel(Protocol):
    info: EmbeddingModelInfo

    def token_count(self, text: str) -> int: ...

    def encode_query(self, text: str) -> Sequence[float]: ...

    def encode_documents(self, texts: Sequence[str]) -> Sequence[Sequence[float]]: ...


@dataclass(frozen=True)
class EmbeddingSession:
    model: EmbeddingModel
    was_loaded: bool
    initialization_ms: float


class EmbeddingProvider(Protocol):
    def session(self) -> AbstractContextManager[EmbeddingSession]: ...
