from fastapi import Response

from app.api.preview import fitting_prefix
from app.ingestion.exceptions import RepositoryLimitExceeded
from app.schemas.verification import DocumentationImpactReport, VerificationPreview


def verification_preview(report: DocumentationImpactReport) -> Response:
    limit = report.verification.max_response_bytes
    metadata = report.model_dump(exclude={"findings", "candidates"})

    def serialize(findings: int, candidates: int) -> bytes:
        preview = VerificationPreview.model_validate(
            metadata
            | {
                "findings": report.findings[:findings],
                "candidates": report.candidates[:candidates],
                "preview_complete": findings == len(report.findings)
                and candidates == len(report.candidates),
            }
        )
        return preview.model_dump_json().encode("utf-8")

    if len(serialize(0, 0)) > limit:
        raise RepositoryLimitExceeded("Verification response metadata exceeded the byte limit")
    findings = fitting_prefix(len(report.findings), limit, lambda count: serialize(count, 0))
    candidates = fitting_prefix(
        len(report.candidates), limit, lambda count: serialize(findings, count)
    )
    return Response(content=serialize(findings, candidates), media_type="application/json")
