from pathlib import Path
from time import perf_counter

from app.changes.semantic_change_service import SemanticChangeService
from app.retrieval.change_query_builder import build_query
from app.retrieval.retrieval_service import PreparedCorpus, RetrievalService, ingestion_request
from app.schemas.changes import CompareRequest, FileChange, RevisionComparison
from app.schemas.deltarag import (
    ChangeCandidate,
    ChangeOutcome,
    DeltaRAGAnalysisRequest,
    DeltaRAGAnalysisResult,
    DeltaRAGAnalysisSummary,
    GeneratedChangeQuery,
    UnmatchedChange,
)
from app.schemas.documentation import DocumentationChunk
from app.schemas.retrieval import RetrievalHit, RetrievalRanking
from app.schemas.semantic_changes import StructuredChange


def add_associations(
    associations: dict[tuple[str, str], ChangeCandidate],
    documents: dict[str, DocumentationChunk],
    change: StructuredChange,
    query: GeneratedChangeQuery,
    hits: list[RetrievalHit],
    limit: int,
) -> bool:
    for hit in hits:
        key = (change.change_id, hit.chunk_id)
        existing = associations.get(key)
        if existing is not None:
            if query.query_id not in existing.query_ids:
                existing.query_ids.append(query.query_id)
            continue
        if len(associations) >= limit:
            return False
        if hit.chunk_id not in documents:
            documents[hit.chunk_id] = DocumentationChunk.model_validate(
                hit.model_dump(include=set(DocumentationChunk.model_fields))
            )
        associations[key] = ChangeCandidate(
            **hit.model_dump(include=set(RetrievalRanking.model_fields)),
            change_id=change.change_id,
            query_ids=[query.query_id],
            change_type=change.change_type,
            qualified_symbol=change.qualified_name,
            chunk_id=hit.chunk_id,
        )
    return True


class DeltaRAGService:
    def __init__(self, changes: SemanticChangeService, retrieval: RetrievalService) -> None:
        self.changes = changes
        self.retrieval = retrieval

    def analyze(
        self, repository_id: str, request: DeltaRAGAnalysisRequest
    ) -> DeltaRAGAnalysisResult:
        started = perf_counter()
        root, comparison = self.pin(repository_id, request)
        return self.analyze_pinned(repository_id, root, comparison, request, started)

    def pin(self, repository_id: str, request: CompareRequest) -> tuple[Path, RevisionComparison]:
        repositories = self.changes.repositories
        root = repositories.open(repository_id)
        base = repositories.resolve_revision(root, request.base_revision)
        head = (
            base
            if request.base_revision == request.head_revision
            else repositories.resolve_revision(root, request.head_revision)
        )
        return root, self.changes.git_changes.compare_pinned(root, base, head)

    def analyze_pinned(
        self,
        repository_id: str,
        root: Path,
        comparison: RevisionComparison,
        request: DeltaRAGAnalysisRequest,
        started: float,
    ) -> DeltaRAGAnalysisResult:
        base, head = comparison.base_sha, comparison.head_sha
        cfg = request.configuration
        structural = self.changes.analyze_comparison(root, repository_id, comparison, cfg.analysis)
        source_seconds = perf_counter() - started

        begin = perf_counter()
        ingestion = self.retrieval.documentation.ingest_pinned(
            root, repository_id, head, ingestion_request(head, cfg.retrieval)
        )
        ingestion_seconds = perf_counter() - begin
        if ingestion.commit_sha != head:
            raise ValueError("Documentation ingestion returned an unexpected commit")

        files: dict[tuple[str, str], FileChange] = {
            (side, path): file
            for file in comparison.files
            for side, path in (("old", file.old_path), ("new", file.new_path))
            if path is not None
        }
        queries: list[GeneratedChangeQuery] = []
        unmatched: list[UnmatchedChange] = []
        candidates: dict[tuple[str, str], ChangeCandidate] = {}
        documents: dict[str, DocumentationChunk] = {}
        generation_seconds = search_seconds = 0.0
        candidates_complete = True

        with self.retrieval.session(request.retrieval_mode) as session:
            corpus = PreparedCorpus(
                repository_id, ingestion, request.retrieval_mode, cfg.retrieval, session
            )
            model = session.model if session is not None else None
            for index, change in enumerate(structural.changes):
                if index >= cfg.max_queries:
                    unmatched.append(
                        UnmatchedChange(
                            change_id=change.change_id,
                            status=ChangeOutcome.QUERY_LIMIT,
                            reason="The analysis reached its query budget.",
                        )
                    )
                    continue
                sides = [
                    files.get((side, evidence.path))
                    for side, evidence in (
                        ("old", change.old_evidence),
                        ("new", change.new_evidence),
                    )
                    if evidence is not None
                ]
                file = sides[0] if sides and all(item is sides[0] for item in sides) else None
                begin = perf_counter()
                query, problem = build_query(
                    change,
                    file,
                    request.query_strategy,
                    cfg.query,
                    count_tokens=model.token_count if model is not None else None,
                    model_limit=model.info.max_input_tokens if model is not None else None,
                )
                generation_seconds += perf_counter() - begin
                if query is None:
                    unmatched.append(
                        UnmatchedChange(
                            change_id=change.change_id,
                            status=ChangeOutcome.QUERY_UNAVAILABLE,
                            reason=problem,
                        )
                    )
                    continue
                queries.append(query)
                begin = perf_counter()
                hits = corpus.search(query.text, request.top_k)
                retained = add_associations(
                    candidates, documents, change, query, hits, cfg.max_associations
                )
                search_seconds += perf_counter() - begin
                if not retained:
                    candidates_complete = False
                    unmatched.append(
                        UnmatchedChange(
                            change_id=change.change_id,
                            status=ChangeOutcome.CANDIDATE_LIMIT,
                            reason="The association budget excluded matches for this change.",
                        )
                    )
                elif not hits:
                    incomplete = (
                        not structural.summary.complete
                        or not corpus.ingestion_complete
                        or not corpus.indexing_complete
                        or bool(query.omitted_fields)
                    )
                    unmatched.append(
                        UnmatchedChange(
                            change_id=change.change_id,
                            status=ChangeOutcome.INCOMPLETE_SEARCH
                            if incomplete
                            else ChangeOutcome.NO_CANDIDATES,
                            reason=(
                                "No candidates were returned from the available evidence."
                                if incomplete
                                else "The completed search returned no ranked chunks."
                            ),
                        )
                    )

        queries_complete = len(queries) == len(structural.changes) and not any(
            query.omitted_fields for query in queries
        )
        complete = (
            structural.summary.complete
            and corpus.ingestion_complete
            and corpus.indexing_complete
            and queries_complete
            and candidates_complete
        )
        warnings = [*structural.warnings, *corpus.warnings]
        if not structural.summary.complete:
            warnings.append("Structural analysis omitted or partially processed source files.")
        if not queries_complete:
            warnings.append("Query evidence or size limits caused fields or changes to be omitted.")
        if not candidates_complete:
            warnings.append("The total association budget excluded ranked candidates.")
        return DeltaRAGAnalysisResult(
            repository_id=repository_id,
            base_sha=base,
            head_sha=head,
            corpus_id=corpus.corpus_id,
            query_strategy=request.query_strategy,
            retrieval_mode=request.retrieval_mode,
            top_k=request.top_k,
            configuration=cfg,
            model=corpus.model,
            summary=DeltaRAGAnalysisSummary(
                structured_changes=len(structural.changes),
                queried_changes=len(queries),
                matched_changes=len({change_id for change_id, _ in candidates}),
                unmatched_or_limited_changes=len(unmatched),
                candidate_associations=len(candidates),
                distinct_chunks=len(documents),
                ingested_chunks=len(ingestion.chunks),
                indexed_chunks=len(corpus.chunks),
                embedded_subdivisions=len(corpus.embeddings),
                source_complete=structural.summary.complete,
                ingestion_complete=corpus.ingestion_complete,
                indexing_complete=corpus.indexing_complete,
                queries_complete=queries_complete,
                candidates_complete=candidates_complete,
                complete=complete,
                source_ms=round(source_seconds * 1000, 3),
                ingestion_ms=round(ingestion_seconds * 1000, 3),
                indexing_ms=round(corpus.indexing_seconds * 1000, 3),
                query_generation_ms=round(generation_seconds * 1000, 3),
                retrieval_ms=round(search_seconds * 1000, 3),
                model_initialization_ms=round(session.initialization_ms, 3) if session else None,
                model_was_loaded=session.was_loaded if session else None,
                total_ms=round((perf_counter() - started) * 1000, 3),
            ),
            changes=structural.changes,
            file_analysis=structural.files,
            queries=queries,
            candidates=list(candidates.values()),
            documents=list(documents.values()),
            unmatched=unmatched,
            warnings=warnings,
        )
