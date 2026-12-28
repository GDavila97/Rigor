import threading
from collections.abc import Callable
from dataclasses import dataclass
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text

from rigor.adapters.postgres.tables import Base
from rigor.application.analysis_jobs import EnqueueAnalysisJob
from rigor.application.documents import UploadDocument, UploadedFile
from rigor.application.projects import CreateProject, DeleteProject
from rigor.application.shared_sources import AttachOpenAccessSource, RemoveSourceText
from rigor.bootstrap import Container
from rigor.config import Settings
from rigor.domain.accounts import UserAccount
from rigor.domain.errors import ConflictError, InvalidValueError, NotFoundError
from rigor.domain.jobs import JobType
from rigor.domain.operations import ModelVersion
from rigor.domain.projects import (
    DocumentVersion,
    Project,
    ProjectStatus,
)
from rigor.domain.sources import SourceText
from rigor.domain.validation import utc_now
from rigor.ports.job_queue import QueueName
from support.documents import EMPTY_PDF
from support.factories import (
    FullProject,
    add_full_project,
    make_document_version,
    make_project,
    make_reference,
    make_source_text,
)

pytestmark = pytest.mark.integration

INDEPENDENT_TABLES = {
    "user_account",
    "external_identity",
    "invitation",
    "session",
    "password_reset",
    "login_throttle",
    "external_cache",
    "model_version",
    "setting",
    "eval_dataset",
    "eval_example",
    "eval_run",
    "test_document",
}


@dataclass(frozen=True, slots=True)
class Scenario:
    container: Container
    user: UserAccount
    model: ModelVersion
    settings: Settings

    def add_full_project(self) -> FullProject:
        with self.container.open_unit_of_work() as work:
            full = add_full_project(work, self.user.id, self.model.id)
            work.commit()
        return full

    def create_project(self) -> Project:
        return CreateProject(self.container.open_unit_of_work)(
            name="Tesis", description=None, owner_id=self.user.id
        )

    def create_version(self, project_id: UUID, file_name: str = "tesis.pdf") -> DocumentVersion:
        return UploadDocument(self.container.open_unit_of_work, self.container.storage)(
            project_id=project_id,
            owner_id=self.user.id,
            document=UploadedFile(name=file_name, content=BytesIO(EMPTY_PDF)),
        )

    def delete_project(self, project_id: UUID) -> None:
        DeleteProject(self.container.open_unit_of_work, self.container.storage)(
            project_id, owner_id=self.user.id
        )

    def attach(self, reference_id: UUID, content: bytes = b"fuente abierta") -> SourceText:
        return AttachOpenAccessSource(self.container.open_unit_of_work, self.container.storage)(
            reference_id=reference_id,
            origin_url="https://example.org/fuente.pdf",
            content=BytesIO(content),
        )

    def remove_source(self, source_text_id: UUID) -> None:
        RemoveSourceText(self.container.open_unit_of_work, self.container.storage)(source_text_id)

    def enqueue(self, version_id: UUID) -> None:
        EnqueueAnalysisJob(self.container.open_unit_of_work)(
            document_version_id=version_id,
            owner_id=self.user.id,
            job_type=JobType.VERIFICATION,
            task="file_check",
            queue=QueueName.CPU,
        )

    def files(self) -> set[str]:
        root = self.settings.data_dir
        return {path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()}

    def count_rows(self) -> dict[str, int]:
        with self.container.engine.connect() as connection:
            return {
                table.name: connection.scalar(select(func.count()).select_from(table)) or 0
                for table in Base.metadata.sorted_tables
            }

    def use_counts(self) -> list[int]:
        with self.container.engine.connect() as connection:
            return list(connection.scalars(text("SELECT use_count FROM shared_file")))

    def queued_jobs(self) -> int:
        with self.container.engine.connect() as connection:
            return connection.scalar(text("SELECT count(*) FROM procrastinate_jobs")) or 0


@pytest.fixture
def scenario(
    container: Container, user: UserAccount, model: ModelVersion, settings: Settings
) -> Scenario:
    return Scenario(container, user, model, settings)


def test_deleting_a_project_leaves_no_rows_in_any_table(scenario: Scenario) -> None:
    before = scenario.count_rows()
    full = scenario.add_full_project()
    dependent = {
        name: rows for name, rows in scenario.count_rows().items() if name not in INDEPENDENT_TABLES
    }
    # Una tabla nueva sin datos aquí haría que la prueba no comprobara nada sobre ella.
    assert min(dependent.values()) >= 1

    scenario.delete_project(full.project.id)

    after = scenario.count_rows()
    assert after == before
    assert all(after[name] == 0 for name in dependent)


def test_deleting_a_project_keeps_the_others(scenario: Scenario) -> None:
    deleted, kept = (scenario.create_project() for _ in range(2))
    for project in (deleted, kept):
        scenario.create_version(project.id)

    scenario.delete_project(deleted.id)

    [remaining] = scenario.files()
    assert remaining.startswith(f"projects/{kept.id}/")
    with scenario.container.open_unit_of_work() as work:
        assert work.projects.find_owned(deleted.id, scenario.user.id) is None
        assert work.projects.find_owned(kept.id, scenario.user.id) == kept


def test_deleting_a_project_withdraws_its_queued_jobs(scenario: Scenario) -> None:
    version = scenario.create_version(scenario.create_project().id)
    scenario.enqueue(version.id)
    # El que se acaba de encolar y el de la extracción.
    assert scenario.queued_jobs() == 2

    scenario.delete_project(version.project_id)

    assert scenario.queued_jobs() == 0


def test_a_project_with_a_running_job_is_not_deleted(scenario: Scenario) -> None:
    full = scenario.add_full_project()
    with scenario.container.open_unit_of_work() as work:
        work.analysis_jobs.update(full.job.start(utc_now()))
        work.commit()
    before = scenario.count_rows()

    with pytest.raises(ConflictError, match="análisis en curso"):
        scenario.delete_project(full.project.id)

    assert scenario.count_rows() == before


def test_deleting_an_unknown_project(scenario: Scenario) -> None:
    with pytest.raises(NotFoundError):
        scenario.delete_project(uuid4())


def test_document_versions_are_numbered_and_stored(scenario: Scenario) -> None:
    project = scenario.create_project()

    first = scenario.create_version(project.id, file_name="../../etc/passwd.pdf")
    second = scenario.create_version(project.id)

    assert (first.number, second.number) == (1, 2)
    assert scenario.files() == {first.file_path.value, second.file_path.value}
    assert "passwd" not in first.file_path.value


def test_simultaneous_uploads_get_different_numbers(scenario: Scenario) -> None:
    project = scenario.create_project()
    numbers: list[int] = []

    def upload() -> None:
        numbers.append(scenario.create_version(project.id).number)

    run_together(upload, times=4)

    assert sorted(numbers) == [1, 2, 3, 4]


def test_a_rejected_version_leaves_no_file(scenario: Scenario) -> None:
    project = scenario.create_project()

    with pytest.raises(InvalidValueError):
        scenario.create_version(project.id, file_name="x" * 300 + ".pdf")

    assert scenario.files() == set()


def test_versions_need_an_available_project(scenario: Scenario) -> None:
    deleting = make_project(scenario.user.id)
    with scenario.container.open_unit_of_work() as work:
        work.projects.add(
            Project(
                id=deleting.id,
                name="En borrado",
                owner_id=scenario.user.id,
                status=ProjectStatus.DELETING,
            )
        )
        work.commit()

    for project_id in (deleting.id, uuid4()):
        with pytest.raises(NotFoundError):
            scenario.create_version(project_id)

    assert scenario.files() == set()


def test_a_shared_file_is_stored_once_and_deleted_with_its_last_use(scenario: Scenario) -> None:
    first, second = scenario.add_full_project(), scenario.add_full_project()
    one = scenario.attach(first.reference.id)
    two = scenario.attach(second.reference.id)
    assert one.file_path is not None
    assert one.shared_file_id == two.shared_file_id
    assert scenario.files() == {one.file_path.value}

    scenario.remove_source(one.id)
    assert scenario.files() == {one.file_path.value}

    scenario.remove_source(two.id)
    assert scenario.files() == set()


def test_deleting_projects_releases_every_use_of_a_shared_file(scenario: Scenario) -> None:
    first, second = scenario.create_project(), scenario.create_project()
    references = []
    with scenario.container.open_unit_of_work() as work:
        for project in (first, second):
            version = make_document_version(project.id)
            work.document_versions.add(version)
            pair = [make_reference(version.id, key) for key in ("a", "b")]
            for reference in pair:
                work.references.add(reference)
            references.append(pair)
        work.commit()
    for reference in (*references[0], references[1][0]):
        scenario.attach(reference.id)
    assert scenario.use_counts() == [3]

    scenario.delete_project(first.id)
    assert scenario.use_counts() == [1]
    assert len(scenario.files()) == 1

    scenario.delete_project(second.id)
    assert scenario.use_counts() == []
    assert scenario.files() == set()


def test_simultaneous_downloads_of_the_same_file_share_it(scenario: Scenario) -> None:
    full = scenario.add_full_project()

    run_together(lambda: scenario.attach(full.reference.id), times=4)

    assert sorted(scenario.use_counts()) == [1, 4]
    assert len(scenario.files()) == 1


def test_a_failed_attachment_leaves_no_file_and_no_use(scenario: Scenario) -> None:
    scenario.add_full_project()
    before = scenario.use_counts()

    with pytest.raises(Exception, match="fk_source_text_reference_id"):
        scenario.attach(uuid4())

    assert scenario.files() == set()
    assert scenario.use_counts() == before


def test_removing_a_private_source_deletes_its_files(scenario: Scenario) -> None:
    full = scenario.add_full_project()
    own = make_source_text(full.reference.id)
    with scenario.container.open_unit_of_work() as work:
        work.source_texts.add(own)
        work.commit()
    assert own.file_path is not None
    assert own.extracted_text_path is not None
    for path in (own.file_path, own.extracted_text_path):
        target = scenario.settings.data_dir / path.value
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"contenido")

    scenario.remove_source(own.id)

    assert scenario.files() == set()
    with pytest.raises(NotFoundError):
        scenario.remove_source(own.id)


def run_together(action: Callable[[], object], times: int) -> None:
    barrier = threading.Barrier(times)

    def run() -> None:
        barrier.wait()
        action()

    threads = [threading.Thread(target=run) for _ in range(times)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
