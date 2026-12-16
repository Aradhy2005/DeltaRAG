from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.deltarag import DeltaRAGAnalysisPreview, DeltaRAGAnalysisResult


def deltarag_preview(result: DeltaRAGAnalysisResult) -> Response:
    limit = result.configuration.max_response_bytes
    metadata = result.model_dump(
        exclude={"changes", "file_analysis", "queries", "candidates", "documents", "unmatched"}
    )

    def serialize(changes: int, files: int) -> bytes:
        selected = result.changes[:changes]
        identifiers = {change.change_id for change in selected}
        candidates = [
            candidate for candidate in result.candidates if candidate.change_id in identifiers
        ]
        chunks = {candidate.chunk_id for candidate in candidates}
        return (
            DeltaRAGAnalysisPreview.model_validate(
                metadata
                | {
                    "changes": selected,
                    "file_analysis": result.file_analysis[:files],
                    "queries": [
                        query for query in result.queries if query.change_id in identifiers
                    ],
                    "candidates": candidates,
                    "documents": [chunk for chunk in result.documents if chunk.chunk_id in chunks],
                    "unmatched": [
                        item for item in result.unmatched if item.change_id in identifiers
                    ],
                    "preview_complete": changes == len(result.changes),
                    "file_analysis_preview_complete": files == len(result.file_analysis),
                }
            )
            .model_dump_json()
            .encode("utf-8")
        )

    if len(serialize(0, 0)) > limit:
        raise RepositoryLimitExceeded("DeltaRAG response metadata exceeded the byte limit")
    changes = fitting_prefix(len(result.changes), limit, lambda count: serialize(count, 0))
    files = fitting_prefix(
        len(result.file_analysis), limit, lambda count: serialize(changes, count)
    )
    return Response(content=serialize(changes, files), media_type="application/json")
