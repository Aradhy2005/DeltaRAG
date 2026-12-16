from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.documentation import (
    DocumentationIngestionPreview,
    DocumentationIngestionResult,
)


def documentation_preview(result: DocumentationIngestionResult) -> Response:
    limit = result.configuration.limits.max_response_bytes

    def serialize(chunk_count: int, skip_count: int) -> bytes:
        preview = DocumentationIngestionPreview(
            repository_id=result.repository_id,
            commit_sha=result.commit_sha,
            configuration=result.configuration,
            summary=result.summary,
            chunks=result.chunks[:chunk_count],
            skipped=result.skipped[:skip_count],
            preview_complete=chunk_count == len(result.chunks),
            skip_details_complete=skip_count == result.summary.skipped_documents,
        )
        return preview.model_dump_json().encode("utf-8")

    if len(serialize(0, 0)) > limit:
        raise RepositoryLimitExceeded("Documentation response metadata exceeded the byte limit")
    chunk_count = fitting_prefix(len(result.chunks), limit, lambda count: serialize(count, 0))
    skip_count = fitting_prefix(
        len(result.skipped),
        limit,
        lambda count: serialize(chunk_count, count),
    )
    return Response(content=serialize(chunk_count, skip_count), media_type="application/json")
