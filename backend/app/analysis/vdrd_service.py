from app.analysis.requirement_extraction import RequirementExtractionService
from app.analysis.requirement_policy import POLICY_VERSION
from app.analysis.vdrd import IncompatiblePolicy, compare_requirements
from app.ingestion.exceptions import RepositoryError
from app.ingestion.repository_service import RepositoryService
from app.schemas.vdrd import RequirementDiffRequest, RequirementDiffResult


class UnsupportedRequirementPolicy(RepositoryError):
    """The requested policy cannot be used for the comparison."""


class RequirementDiffService:
    def __init__(self, repositories: RepositoryService) -> None:
        self.repositories = repositories
        self.extractor = RequirementExtractionService(repositories)

    def compare(self, repository_id: str, request: RequirementDiffRequest) -> RequirementDiffResult:
        root = self.repositories.open(repository_id)
        if request.policy_version is not None and request.policy_version != POLICY_VERSION:
            raise UnsupportedRequirementPolicy("The requested requirement policy is not supported")
        base_sha = self.repositories.resolve_revision(root, request.base_revision)
        target_sha = self.repositories.resolve_revision(root, request.target_revision)
        base = self.extractor.extract_pinned(repository_id, root, base_sha)
        target = self.extractor.extract_pinned(repository_id, root, target_sha)
        try:
            return compare_requirements(base, target, max_records=request.max_records)
        except IncompatiblePolicy as exc:
            raise UnsupportedRequirementPolicy(
                "Requirement policy compatibility check failed"
            ) from exc
