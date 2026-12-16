"""Execute genuine local verification on the separate, synthetic Phase 08 fixture."""

import argparse
import json
from collections.abc import Callable
from pathlib import Path

from app.analysis.deltarag_service import DeltaRAGService
from app.analysis.verification_service import VerificationService
from app.changes.semantic_change_service import SemanticChangeService
from app.ingestion.documentation_service import DocumentationService
from app.ingestion.exceptions import RepositoryError
from app.ingestion.repository_service import RepositoryService
from app.providers.llm import Generation, LLMSettings, OllamaProvider
from app.providers.sentence_transformers import SentenceTransformerProvider
from app.retrieval.retrieval_service import RetrievalService, ingestion_request
from app.schemas.deltarag import ChangeQueryStrategy
from app.schemas.retrieval import RetrievalMode
from app.schemas.verification import (
    OracleSelector,
    OracleVerificationRequest,
    VerificationMode,
    VerificationRequest,
)

VARIANTS = {
    "B1": (
        ChangeQueryStrategy.UNSTRUCTURED_DELTA,
        RetrievalMode.LEXICAL,
        VerificationMode.HEAD_ONLY,
    ),
    "B3": (
        ChangeQueryStrategy.UNSTRUCTURED_DELTA,
        RetrievalMode.SEMANTIC,
        VerificationMode.HEAD_ONLY,
    ),
    "B4": (
        ChangeQueryStrategy.UNSTRUCTURED_DELTA,
        RetrievalMode.HYBRID,
        VerificationMode.HEAD_ONLY,
    ),
    "D1": (ChangeQueryStrategy.STRUCTURED_DELTA, RetrievalMode.HYBRID, VerificationMode.HEAD_ONLY),
    "D2": (ChangeQueryStrategy.STRUCTURED_DELTA, RetrievalMode.HYBRID, VerificationMode.TEMPORAL),
    "oracle": (
        ChangeQueryStrategy.STRUCTURED_DELTA,
        RetrievalMode.LEXICAL,
        VerificationMode.TEMPORAL,
    ),
}
FIXTURE = Path(__file__).resolve().parents[1] / "demo_repos" / "phase08-verification"
REPO = "verification"


class RecordedOllama(OllamaProvider):
    """Explicitly record successful raw model outputs for this synthetic run only."""

    def __init__(self, settings: LLMSettings, enabled: bool) -> None:
        super().__init__(settings)
        self.enabled = enabled
        self.records: list[dict[str, object]] = []

    def generate(
        self,
        system: str,
        data: dict[str, object],
        schema: dict[str, object],
        deadline: float,
        consume_call: Callable[[], None],
    ) -> Generation:
        answer = super().generate(system, data, schema, deadline, consume_call)
        if self.enabled:
            self.records.append(
                {
                    "task": "verification" if "claim_id" in data else "extraction",
                    "claim_id": data.get("claim_id"),
                    "snapshot": data.get("snapshot"),
                    "raw_model_output": answer.text,
                    "input_tokens": answer.input_tokens,
                    "output_tokens": answer.output_tokens,
                }
            )
        return answer


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=VARIANTS, required=True)
    parser.add_argument("--base", required=True, help="Full pinned fixture base commit ID")
    parser.add_argument("--head", required=True, help="Full pinned fixture head commit ID")
    parser.add_argument("--record-raw", action="store_true")
    args = parser.parse_args()
    settings = LLMSettings()
    repositories = RepositoryService({REPO: FIXTURE})
    source = SemanticChangeService(repositories)
    documentation = DocumentationService(repositories)
    pipeline = DeltaRAGService(
        source, RetrievalService(documentation, SentenceTransformerProvider())
    )
    query, retrieval, mode = VARIANTS[args.variant]
    request: VerificationRequest = VerificationRequest(
        base_revision=args.base,
        head_revision=args.head,
        query_strategy=query,
        retrieval_mode=retrieval,
        verification_mode=mode,
    )
    provider = RecordedOllama(settings, args.record_raw)
    try:
        if args.variant == "oracle":
            root, comparison = pipeline.pin(REPO, request)
            structural = source.analyze_comparison(
                root, REPO, comparison, request.configuration.analysis
            )
            docs = documentation.ingest_pinned(
                root,
                REPO,
                comparison.head_sha,
                ingestion_request(comparison.head_sha, request.configuration.retrieval),
            )
            changes = {
                Path(change.new_evidence.path).stem: change.change_id
                for change in structural.changes
                if change.new_evidence is not None
            }
            by_case = {Path(chunk.path).stem: chunk.chunk_id for chunk in docs.chunks}
            request = OracleVerificationRequest(
                **request.model_dump(),
                selections=[
                    OracleSelector(
                        change_id=changes["a" if case == "e" else case], chunk_id=by_case[case]
                    )
                    for case in "abcdefghij"
                ],
            )
        report = VerificationService(pipeline, provider, settings).analyze(REPO, request)
    except RepositoryError as exc:
        parser.exit(1, f"{type(exc).__name__}: {exc}\n")
    print(
        json.dumps(
            {
                "variant": args.variant,
                "report": report.model_dump(mode="json"),
                "model_responses": provider.records if args.record_raw else None,
            },
            ensure_ascii=True,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
