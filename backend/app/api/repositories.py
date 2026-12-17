from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.analysis.baseline_service import BaselineService
from app.analysis.deltarag_service import DeltaRAGService
from app.analysis.requirement_extraction import RequirementExtractionService
from app.analysis.vdrd_service import RequirementDiffService, UnsupportedRequirementPolicy
from app.analysis.verification_service import (
    InvalidVerificationSelection,
    VerificationBusy,
    VerificationService,
)
from app.api.deltarag import deltarag_preview
from app.api.documentation import documentation_preview
from app.api.errors import error_response
from app.api.impact import baseline_preview
from app.api.retrieval import retrieval_preview
from app.api.semantic_changes import semantic_analysis_preview
from app.api.verification import verification_preview
from app.changes.change_service import ChangeService
from app.changes.semantic_change_service import SemanticChangeService
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.exceptions import (
    GitOutputError,
    GitTimeout,
    GitUnavailable,
    InvalidRevision,
    InvalidSnapshotPath,
    RepositoryError,
    RepositoryLimitExceeded,
    RepositoryUnavailable,
    RevisionNotFound,
    SnapshotFileNotFound,
    UnknownRepository,
)
from app.ingestion.repository_service import RepositoryService
from app.providers.embeddings import (
    EmbeddingBusy,
    EmbeddingFailure,
    EmbeddingInputError,
    EmbeddingUnavailable,
)
from app.providers.llm import (
    LLMFailure,
    LLMLimit,
    LLMSettings,
    LLMTimeout,
    LLMUnavailable,
    OllamaProvider,
)
from app.providers.sentence_transformers import SentenceTransformerProvider
from app.retrieval.retrieval_service import RetrievalService
from app.schemas.changes import CompareRequest, RevisionComparison
from app.schemas.deltarag import DeltaRAGAnalysisPreview, DeltaRAGAnalysisRequest
from app.schemas.documentation import DocumentationIngestionPreview, DocumentationIngestionRequest
from app.schemas.impact import BaselinePreview, BaselineRequest
from app.schemas.repository import (
    MAX_HISTORY,
    MAX_PAGE_SIZE,
    CommitHistory,
    RepositoryId,
    RepositoryInfo,
    RepositoryReference,
    Revision,
    SnapshotContent,
    SnapshotPage,
)
from app.schemas.requirements import ExtractionRequest, ExtractionResult
from app.schemas.retrieval import RetrievalPreview, RetrievalRequest
from app.schemas.semantic_changes import SemanticAnalysisPreview, SemanticAnalysisRequest
from app.schemas.vdrd import RequirementDiffRequest, RequirementDiffResult
from app.schemas.verification import (
    ClaimComparison,
    CompareClaimRequest,
    OracleVerificationRequest,
    VerificationPreview,
    VerificationRequest,
)

ERRORS: dict[type[RepositoryError], tuple[int, str]] = {
    UnknownRepository: (404, "repository_not_found"),
    RevisionNotFound: (404, "revision_not_found"),
    SnapshotFileNotFound: (404, "file_not_found"),
    InvalidRevision: (422, "invalid_revision"),
    InvalidSnapshotPath: (422, "invalid_snapshot_path"),
    RepositoryLimitExceeded: (413, "repository_limit_exceeded"),
    RepositoryUnavailable: (503, "repository_unavailable"),
    GitUnavailable: (503, "git_unavailable"),
    GitTimeout: (504, "git_timeout"),
    GitOutputError: (502, "git_output_error"),
    EmbeddingInputError: (422, "embedding_input_error"),
    EmbeddingFailure: (502, "embedding_failure"),
    EmbeddingUnavailable: (503, "embedding_unavailable"),
    EmbeddingBusy: (503, "embedding_busy"),
    LLMUnavailable: (503, "llm_unavailable"),
    LLMFailure: (502, "llm_failure"),
    LLMTimeout: (504, "llm_timeout"),
    LLMLimit: (413, "llm_limit"),
    InvalidVerificationSelection: (422, "invalid_verification_selection"),
    VerificationBusy: (503, "verification_busy"),
    UnsupportedRequirementPolicy: (422, "unsupported_requirement_policy"),
}


class RepositoryErrorDetail(BaseModel):
    code: str
    message: str


class RepositoryErrorResponse(BaseModel):
    error: RepositoryErrorDetail


async def handle_repository_error(_request: Request, exc: RepositoryError) -> JSONResponse:
    status, code = ERRORS.get(type(exc), (500, "internal_error"))
    message = str(exc) if status != 500 else "Internal server error"
    return error_response(status, code, message)


def repository_router(
    service: RepositoryService,
    *,
    embedding_concurrency: int = 1,
    llm: LLMSettings | None = None,
) -> APIRouter:
    router = APIRouter(
        prefix="/repositories",
        tags=["local repositories"],
        responses={
            404: {"model": RepositoryErrorResponse, "description": "Resource not found"},
            413: {"model": RepositoryErrorResponse, "description": "Repository limit exceeded"},
            422: {"model": RepositoryErrorResponse, "description": "Invalid request"},
            502: {"model": RepositoryErrorResponse, "description": "Unreadable Git output"},
            503: {"model": RepositoryErrorResponse, "description": "Repository or Git unavailable"},
            504: {"model": RepositoryErrorResponse, "description": "Git timed out"},
        },
    )
    changes = ChangeService(service)
    semantic_changes = SemanticChangeService(service)
    documentation = DocumentationService(service)
    baseline = BaselineService(service)
    retrieval = RetrievalService(
        documentation, SentenceTransformerProvider(concurrency=embedding_concurrency)
    )
    deltarag = DeltaRAGService(semantic_changes, retrieval)
    llm_settings = llm if llm is not None else LLMSettings()
    verification = VerificationService(deltarag, OllamaProvider(llm_settings), llm_settings)

    @router.get("", summary="List authorized local repositories")
    def repositories() -> list[RepositoryReference]:
        return service.list_repositories()

    @router.get("/{repository_id}", summary="Get current repository metadata")
    def repository(repository_id: RepositoryId) -> RepositoryInfo:
        return service.information(repository_id)

    @router.get("/{repository_id}/commits", summary="List commits reachable from a revision")
    def commits(
        repository_id: RepositoryId,
        revision: Revision = "HEAD",
        limit: Annotated[int, Query(ge=1, le=MAX_HISTORY)] = 20,
    ) -> CommitHistory:
        return service.history(repository_id, revision, limit)

    @router.get("/{repository_id}/files", summary="List a page of tracked snapshot files")
    def files(
        repository_id: RepositoryId,
        revision: Revision = "HEAD",
        offset: Annotated[int, Query(ge=0)] = 0,
        limit: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = 50,
    ) -> SnapshotPage:
        return service.files(repository_id, revision, offset, limit)

    @router.get("/{repository_id}/file", summary="Read a file or range in a committed snapshot")
    def file(
        repository_id: RepositoryId,
        path: Annotated[str, Query(min_length=1, max_length=4096)],
        revision: Revision = "HEAD",
        start_line: Annotated[int | None, Query(ge=1)] = None,
        end_line: Annotated[int | None, Query(ge=1)] = None,
    ) -> SnapshotContent:
        return service.file(repository_id, revision, path, start_line, end_line)

    @router.post("/{repository_id}/compare", summary="Compare two immutable Git snapshots")
    def compare(repository_id: RepositoryId, comparison: CompareRequest) -> RevisionComparison:
        return changes.compare(repository_id, comparison.base_revision, comparison.head_revision)

    @router.post(
        "/{repository_id}/documentation/ingest",
        summary="Ingest documentation from a pinned Git snapshot",
        response_model=DocumentationIngestionPreview,
    )
    def ingest_documentation(
        repository_id: RepositoryId,
        ingestion: DocumentationIngestionRequest,
    ) -> Response:
        return documentation_preview(documentation.ingest(repository_id, ingestion))

    @router.post(
        "/{repository_id}/changes/analyze",
        summary="Analyze Python structural changes between pinned Git commits",
        response_model=SemanticAnalysisPreview,
    )
    def analyze_changes(repository_id: RepositoryId, request: SemanticAnalysisRequest) -> Response:
        return semantic_analysis_preview(semantic_changes.analyze(repository_id, request))

    @router.post(
        "/{repository_id}/analysis/baseline",
        summary="Run deterministic B0 documentation impact analysis",
        response_model=BaselinePreview,
    )
    def analyze_baseline(repository_id: RepositoryId, request: BaselineRequest) -> Response:
        return baseline_preview(baseline.analyze(repository_id, request))

    @router.post(
        "/{repository_id}/retrieval/search",
        summary="Search documentation in a pinned Git snapshot",
        response_model=RetrievalPreview,
        responses={
            502: {"model": RepositoryErrorResponse, "description": "Git or embedding failure"},
            503: {"model": RepositoryErrorResponse, "description": "Git or model unavailable"},
        },
    )
    def search_documentation(repository_id: RepositoryId, request: RetrievalRequest) -> Response:
        return retrieval_preview(retrieval.search(repository_id, request))

    @router.post(
        "/{repository_id}/analysis/deltarag",
        summary="Generate queries from pinned code changes and retrieve head documentation",
        response_model=DeltaRAGAnalysisPreview,
        responses={
            502: {"model": RepositoryErrorResponse, "description": "Git or embedding failure"},
            503: {"model": RepositoryErrorResponse, "description": "Git or model unavailable"},
        },
    )
    def analyze_deltarag(repository_id: RepositoryId, request: DeltaRAGAnalysisRequest) -> Response:
        return deltarag_preview(deltarag.analyze(repository_id, request))

    @router.post(
        "/{repository_id}/analysis/verify",
        summary="Verify retrieved documentation against pinned source snapshots",
        response_model=VerificationPreview,
    )
    def verify(repository_id: RepositoryId, request: VerificationRequest) -> Response:
        return verification_preview(verification.analyze(repository_id, request))

    @router.post(
        "/{repository_id}/analysis/verify/oracle",
        summary="Verify explicit historical candidates without retrieval (diagnostic)",
        response_model=VerificationPreview,
    )
    def verify_oracle(repository_id: RepositoryId, request: OracleVerificationRequest) -> Response:
        return verification_preview(verification.analyze(repository_id, request))

    @router.post(
        "/{repository_id}/analysis/verify/claim",
        summary="Compare an explicit static claim against two pinned snapshots without a model",
        response_model=ClaimComparison,
    )
    def verify_claim(repository_id: RepositoryId, request: CompareClaimRequest) -> ClaimComparison:
        return verification.compare_selected_claim(repository_id, request)

    extractor = RequirementExtractionService(service)

    @router.post(
        "/{repository_id}/analysis/requirements/extract",
        summary="Derive documentation requirements from a pinned source snapshot",
        response_model=ExtractionResult,
    )
    def extract_requirements(
        repository_id: RepositoryId, request: ExtractionRequest
    ) -> ExtractionResult:
        return extractor.extract(repository_id, request.revision)

    requirement_diff = RequirementDiffService(service)

    @router.post(
        "/{repository_id}/analysis/requirements/diff",
        summary="Compare pinned documentation requirements without a model",
        response_model=RequirementDiffResult,
    )
    def diff_requirements(
        repository_id: RepositoryId, request: RequirementDiffRequest
    ) -> RequirementDiffResult:
        return requirement_diff.compare(repository_id, request)

    return router
