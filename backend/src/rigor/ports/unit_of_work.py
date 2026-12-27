from collections.abc import Callable
from types import TracebackType
from typing import Protocol, Self

from rigor.ports.job_queue import JobQueue
from rigor.ports.repositories import (
    AnalysisJobRepository,
    CitationRepository,
    DocumentVersionRepository,
    EvaluationRepository,
    ExternalCacheRepository,
    InvitationRepository,
    LoginThrottleRepository,
    ModelVersionRepository,
    PasswordResetRepository,
    ProjectRepository,
    ReferenceRepository,
    SessionRepository,
    SettingRepository,
    SharedFileRepository,
    SourceTextRepository,
    UserRepository,
    UserReviewRepository,
    VerdictRepository,
)


class UnitOfWork(Protocol):
    """Una transacción. Al salir del bloque sin llamar a `commit`, todo se deshace."""

    users: UserRepository
    invitations: InvitationRepository
    sessions: SessionRepository
    password_resets: PasswordResetRepository
    login_throttles: LoginThrottleRepository
    projects: ProjectRepository
    document_versions: DocumentVersionRepository
    references: ReferenceRepository
    source_texts: SourceTextRepository
    shared_files: SharedFileRepository
    citations: CitationRepository
    verdicts: VerdictRepository
    user_reviews: UserReviewRepository
    analysis_jobs: AnalysisJobRepository
    external_cache: ExternalCacheRepository
    model_versions: ModelVersionRepository
    settings: SettingRepository
    evaluation: EvaluationRepository
    queue: JobQueue

    def __enter__(self) -> Self: ...

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None: ...

    def commit(self) -> None: ...


type UnitOfWorkFactory = Callable[[], UnitOfWork]
