from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.impact import BaselinePreview, BaselineResult


def baseline_preview(result: BaselineResult) -> Response:
    limit = result.configuration.limits.max_response_bytes
    metadata = result.model_dump(exclude={"candidates", "findings", "unmatched"})

    def serialize(candidates: int, findings: int, unmatched: int) -> bytes:
        preview = BaselinePreview.model_validate(
            metadata
            | {
                "candidates": result.candidates[:candidates],
                "findings": result.findings[:findings],
                "unmatched": result.unmatched[:unmatched],
                "preview_complete": (
                    candidates == len(result.candidates)
                    and findings == len(result.findings)
                    and unmatched == len(result.unmatched)
                ),
            }
        )
        return preview.model_dump_json().encode("utf-8")

    if len(serialize(0, 0, 0)) > limit:
        raise RepositoryLimitExceeded("Baseline response metadata exceeded the byte limit")
    candidates = fitting_prefix(len(result.candidates), limit, lambda count: serialize(count, 0, 0))
    findings = fitting_prefix(
        len(result.findings), limit, lambda count: serialize(candidates, count, 0)
    )
    unmatched = fitting_prefix(
        len(result.unmatched), limit, lambda count: serialize(candidates, findings, count)
    )
    return Response(
        content=serialize(candidates, findings, unmatched), media_type="application/json"
    )
