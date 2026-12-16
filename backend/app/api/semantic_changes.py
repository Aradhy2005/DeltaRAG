from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.semantic_changes import SemanticAnalysisPreview, SemanticAnalysisResult


def semantic_analysis_preview(result: SemanticAnalysisResult) -> Response:
    limit = result.limits.max_response_bytes

    def serialize(change_count: int, file_count: int) -> bytes:
        preview = SemanticAnalysisPreview(
            repository_id=result.repository_id,
            base_sha=result.base_sha,
            head_sha=result.head_sha,
            limits=result.limits,
            summary=result.summary,
            warnings=result.warnings,
            changes=result.changes[:change_count],
            files=result.files[:file_count],
            preview_complete=change_count == len(result.changes),
            file_details_complete=file_count == len(result.files),
        )
        return preview.model_dump_json().encode("utf-8")

    if len(serialize(0, 0)) > limit:
        raise RepositoryLimitExceeded("Analysis response metadata exceeded the byte limit")
    changes = fitting_prefix(len(result.changes), limit, lambda count: serialize(count, 0))
    files = fitting_prefix(len(result.files), limit, lambda count: serialize(changes, count))
    return Response(content=serialize(changes, files), media_type="application/json")
