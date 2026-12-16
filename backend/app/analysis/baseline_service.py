from time import perf_counter

from app.changes.semantic_change_service import SemanticChangeService
from app.detection.deterministic_detector import detect
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.repository_service import RepositoryService
from app.schemas.documentation import DocumentationIngestionRequest
from app.schemas.impact import BaselineRequest, BaselineResult


class BaselineService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories
        self.source_changes = SemanticChangeService(repositories)
        self.documentation = DocumentationService(repositories)

    def analyze(self, repository_id: str, request: BaselineRequest) -> BaselineResult:
        started = perf_counter()
        root = self.repositories.open(repository_id)
        base = self.repositories.resolve_revision(root, request.base_revision)
        head = (
            base
            if request.head_revision == request.base_revision
            else self.repositories.resolve_revision(root, request.head_revision)
        )
        config = request.configuration
        source = self.source_changes.analyze_pinned(
            root, repository_id, base, head, config.analysis
        )
        docs = self.documentation.ingest_pinned(
            root,
            repository_id,
            head,
            DocumentationIngestionRequest(
                revision=head, chunking=config.chunking, limits=config.ingestion
            ),
        )
        result = detect(source, docs, config)
        result.summary.duration_ms = round((perf_counter() - started) * 1000, 3)
        return result
