from collections.abc import Callable
from types import TracebackType
from typing import Any, Self, cast

from psycopg import Connection
from sqlalchemy.orm import Session, sessionmaker

from rigor.adapters.postgres.repositories.accounts import (
    PostgresInvitationRepository,
    PostgresLoginThrottleRepository,
    PostgresPasswordResetRepository,
    PostgresSessionRepository,
    PostgresUserRepository,
)
from rigor.adapters.postgres.repositories.bibliography import PostgresReferenceRepository
from rigor.adapters.postgres.repositories.citations import PostgresCitationRepository
from rigor.adapters.postgres.repositories.evaluation import PostgresEvaluationRepository
from rigor.adapters.postgres.repositories.operations import (
    PostgresAnalysisJobRepository,
    PostgresExternalCacheRepository,
    PostgresModelVersionRepository,
    PostgresSettingRepository,
)
from rigor.adapters.postgres.repositories.projects import (
    PostgresDocumentVersionRepository,
    PostgresProjectRepository,
)
from rigor.adapters.postgres.repositories.reviews import PostgresUserReviewRepository
from rigor.adapters.postgres.repositories.sources import (
    PostgresSharedFileRepository,
    PostgresSourceTextRepository,
)
from rigor.adapters.postgres.repositories.verdicts import PostgresVerdictRepository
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


class PostgresUnitOfWork:
    def __init__(
        self,
        open_session: sessionmaker[Session],
        create_queue: Callable[[Callable[[], Connection[Any]]], JobQueue],
    ) -> None:
        self._open_session = open_session
        self._create_queue = create_queue

    def __enter__(self) -> Self:
        session = self._session = self._open_session()
        self.users: UserRepository = PostgresUserRepository(session)
        self.invitations: InvitationRepository = PostgresInvitationRepository(session)
        self.sessions: SessionRepository = PostgresSessionRepository(session)
        self.password_resets: PasswordResetRepository = PostgresPasswordResetRepository(session)
        self.login_throttles: LoginThrottleRepository = PostgresLoginThrottleRepository(session)
        self.projects: ProjectRepository = PostgresProjectRepository(session)
        self.document_versions: DocumentVersionRepository = PostgresDocumentVersionRepository(
            session
        )
        self.references: ReferenceRepository = PostgresReferenceRepository(session)
        self.source_texts: SourceTextRepository = PostgresSourceTextRepository(session)
        self.shared_files: SharedFileRepository = PostgresSharedFileRepository(session)
        self.citations: CitationRepository = PostgresCitationRepository(session)
        self.verdicts: VerdictRepository = PostgresVerdictRepository(session)
        self.user_reviews: UserReviewRepository = PostgresUserReviewRepository(session)
        self.analysis_jobs: AnalysisJobRepository = PostgresAnalysisJobRepository(session)
        self.external_cache: ExternalCacheRepository = PostgresExternalCacheRepository(session)
        self.model_versions: ModelVersionRepository = PostgresModelVersionRepository(session)
        self.settings: SettingRepository = PostgresSettingRepository(session)
        self.evaluation: EvaluationRepository = PostgresEvaluationRepository(session)
        self.queue: JobQueue = self._create_queue(self._driver_connection)
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        # Cerrar la sesión deshace lo que no se haya confirmado.
        self._session.close()

    def commit(self) -> None:
        self._session.commit()

    def _driver_connection(self) -> Connection[Any]:
        return cast("Connection[Any]", self._session.connection().connection.driver_connection)
