class RepositoryError(Exception):
    """A repository operation failed with a public-safe message."""


class UnknownRepository(RepositoryError):
    pass


class RepositoryUnavailable(RepositoryError):
    pass


class GitUnavailable(RepositoryError):
    pass


class InvalidRevision(RepositoryError):
    pass


class RevisionNotFound(RepositoryError):
    pass


class InvalidSnapshotPath(RepositoryError):
    pass


class SnapshotFileNotFound(RepositoryError):
    pass


class RepositoryLimitExceeded(RepositoryError):
    pass


class GitTimeout(RepositoryError):
    pass


class GitOutputError(RepositoryError):
    pass
