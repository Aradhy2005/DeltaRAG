from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.retrieval import RetrievalPreview, RetrievalResult


def retrieval_preview(result: RetrievalResult) -> Response:
    limit = result.configuration.max_response_bytes
    metadata = result.model_dump(exclude={"hits"})

    def serialize(count: int) -> bytes:
        return (
            RetrievalPreview.model_validate(
                metadata
                | {"hits": result.hits[:count], "preview_complete": count == len(result.hits)}
            )
            .model_dump_json()
            .encode()
        )

    if len(serialize(0)) > limit:
        raise RepositoryLimitExceeded("Retrieval response metadata exceeded the byte limit")
    return Response(
        content=serialize(fitting_prefix(len(result.hits), limit, serialize)),
        media_type="application/json",
    )
