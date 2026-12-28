from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from rigor.bootstrap import Container
from rigor.domain import evaluation
from rigor.domain.accounts import ExternalProvider, UserAccount
from rigor.domain.bibliography import ReferenceDataSource
from rigor.domain.citations import CitationReference
from rigor.domain.operations import ExternalCacheEntry, ModelType, ModelVersion, Setting
from rigor.domain.projects import ExtractionWarning
from rigor.domain.sources import EvidenceLevel, SourceText
from rigor.domain.values import EmailAddress, RecordOrigin, StoragePath
from rigor.domain.verdicts import VerdictLabel
from support.factories import (
    NOW,
    FullProject,
    add_full_project,
    make_citation,
    make_document_version,
    make_external_identity,
    make_invitation,
    make_project,
    make_reference,
    make_session,
    make_source_text,
    make_user,
)

pytestmark = pytest.mark.integration


@pytest.fixture
def full(container: Container, user: UserAccount, model: ModelVersion) -> FullProject:
    with container.open_unit_of_work() as work:
        full = add_full_project(work, user.id, model.id)
        work.commit()
    return full


def test_accounts(container: Container, user: UserAccount) -> None:
    identity = make_external_identity(user.id)
    invitation = make_invitation(user.id)
    session = make_session(user.id)
    with container.open_unit_of_work() as work:
        work.users.add_external_identity(identity)
        work.invitations.add(invitation)
        work.sessions.add(session)
        work.commit()

    with container.open_unit_of_work() as work:
        assert work.users.get(user.id) == user
        assert work.users.find_by_email(user.email) == user
        assert work.users.find_by_email(EmailAddress("nadie@example.org")) is None
        assert work.users.find_external_identity(identity.provider, "1234") == identity
        assert work.users.find_external_identity(ExternalProvider.GOOGLE, "1234") is None
        assert work.invitations.find_by_token_hash(invitation.token_hash) == invitation
        assert work.invitations.find_by_token_hash("otro") is None
        assert work.sessions.find_by_token_hash(session.token_hash) == session
        assert work.sessions.find_by_token_hash("otro") is None


def test_an_email_belongs_to_one_account(container: Container, user: UserAccount) -> None:
    with container.open_unit_of_work() as work, pytest.raises(IntegrityError):
        work.users.add(make_user(user.email.value.upper()))


def test_projects_and_documents(container: Container, full: FullProject) -> None:
    project, version = full.project, full.document_version
    with container.open_unit_of_work() as work:
        assert work.projects.find_owned(project.id, project.owner_id) == project
        assert work.projects.lock_owned(project.id, project.owner_id) == project
        assert work.projects.list_by_owner(project.owner_id) == [project]
        assert work.document_versions.get(version.id) == version
        assert work.document_versions.next_number(project.id) == 2
        assert work.document_versions.next_number(uuid4()) == 1
        assert work.document_versions.list_reference_files(version.id) == [full.reference_file]


def test_bibliography_and_sources(container: Container, full: FullProject) -> None:
    with container.open_unit_of_work() as work:
        version_id = full.document_version.id
        assert work.references.list_by_document_version(version_id) == [full.reference]
        assert work.references.get_resolution(full.reference.id) == full.resolution
        assert work.source_texts.get(full.source_text.id) == full.source_text


def test_a_source_without_text(container: Container, full: FullProject) -> None:
    missing = SourceText(reference_id=full.reference.id, level=EvidenceLevel.NONE, created_at=NOW)
    with container.open_unit_of_work() as work:
        work.source_texts.add(missing)
        work.commit()

    with container.open_unit_of_work() as work:
        assert work.source_texts.get(missing.id) == missing


def test_citations_and_verdicts(container: Container, full: FullProject) -> None:
    with container.open_unit_of_work() as work:
        citations, verdicts = work.citations, work.verdicts
        assert citations.list_by_document_version(full.document_version.id) == [full.citation]
        assert citations.list_references(full.citation.id) == [full.link]
        assert citations.list_claims(full.citation.id) == [full.claim]
        assert citations.list_special_checks(full.claim.id) == [full.special_check]
        assert verdicts.list_by_claim(full.claim.id) == [full.verdict]
        assert verdicts.get_trace(full.verdict.id) == full.trace
        assert verdicts.get_combined(full.citation.id) == full.combined_verdict


def test_extracted_and_corrected_data(container: Container, full: FullProject) -> None:
    version = replace(
        make_document_version(full.project.id, number=2),
        extracted_text_path=StoragePath("projects/p/texto.json"),
        extraction_warnings=(ExtractionWarning.INCLUDE_LOOP, ExtractionWarning.MACROS_IGNORED),
    )
    reference = replace(
        make_reference(version.id),
        position=7,
        data_source=ReferenceDataSource.USER,
        corrected_at=NOW,
        dismissed_at=NOW + timedelta(hours=1),
    )
    citation = replace(
        make_citation(version.id),
        missing_keys=("soto2015", "ruiz2019"),
        corrected_at=NOW,
        dismissed_at=NOW + timedelta(hours=1),
    )
    link = CitationReference(
        citation_id=citation.id,
        reference_id=reference.id,
        position=2,
        confidence=0.35,
        origin=RecordOrigin.USER,
    )
    with container.open_unit_of_work() as work:
        work.document_versions.add(version)
        work.references.add(reference)
        work.citations.add(citation)
        work.citations.add_reference(link)
        work.commit()

    with container.open_unit_of_work() as work:
        assert work.document_versions.get(version.id) == version
        assert work.references.list_by_document_version(version.id) == [reference]
        assert work.citations.list_by_document_version(version.id) == [citation]
        assert work.citations.list_references(citation.id) == [link]


def test_missing_records_are_none(container: Container) -> None:
    unknown = uuid4()
    with container.open_unit_of_work() as work:
        assert work.users.get(unknown) is None
        assert work.projects.find_owned(unknown, unknown) is None
        assert work.projects.lock_owned(unknown, unknown) is None
        assert work.document_versions.get(unknown) is None
        assert work.references.get_resolution(unknown) is None
        assert work.source_texts.get(unknown) is None
        assert work.source_texts.delete(unknown) is None
        assert work.verdicts.get_trace(unknown) is None
        assert work.verdicts.get_combined(unknown) is None
        assert work.analysis_jobs.get(unknown) is None
        assert work.analysis_jobs.lock(unknown) is None
        assert work.model_versions.get(unknown) is None
        assert work.settings.get("nada") is None
        assert work.evaluation.get_dataset(unknown) is None


def test_reviews_point_to_any_target(container: Container, full: FullProject) -> None:
    with container.open_unit_of_work() as work:
        for review in full.reviews:
            assert work.user_reviews.list_by_target(review.target) == [review]


def test_analysis_jobs(container: Container, full: FullProject) -> None:
    changed = full.job.start(NOW).save_step("hash", {"ok": True}, progress=75).linked_to(7)
    with container.open_unit_of_work() as work:
        assert work.analysis_jobs.get(full.job.id) == full.job
        work.analysis_jobs.update(changed)
        work.commit()

    with container.open_unit_of_work() as work:
        assert work.analysis_jobs.lock(full.job.id) == changed
        assert work.analysis_jobs.list_active_by_project(full.project.id) == [changed]
        work.analysis_jobs.update(changed.complete(NOW))
        assert work.analysis_jobs.list_active_by_project(full.project.id) == []


def test_external_cache_expires_and_is_replaced(container: Container) -> None:
    first = ExternalCacheEntry(
        provider="crossref",
        query_key="consulta",
        response={"found": False},
        fetched_at=NOW,
        expires_at=NOW + timedelta(days=1),
    )
    second = ExternalCacheEntry(
        provider="crossref",
        query_key="consulta",
        response=[1, 2],
        fetched_at=NOW + timedelta(hours=1),
        expires_at=NOW + timedelta(days=2),
    )
    with container.open_unit_of_work() as work:
        work.external_cache.save(first)
        assert work.external_cache.find("crossref", "consulta", NOW) == first
        assert work.external_cache.find("crossref", "consulta", first.expires_at) is None
        work.commit()

    with container.open_unit_of_work() as work:
        work.external_cache.save(second)
        found = work.external_cache.find("crossref", "consulta", first.expires_at)

    assert found is not None
    assert (found.id, found.response) == (first.id, [1, 2])


def test_models_and_settings(container: Container, model: ModelVersion) -> None:
    with container.open_unit_of_work() as work:
        assert work.model_versions.get(model.id) == model
        assert work.model_versions.list_active(ModelType.EMBEDDINGS) == [model]
        assert work.model_versions.list_active(ModelType.LLM) == []
        work.settings.save(Setting(key="offline", value=True))
        work.settings.save(Setting(key="offline", value=False))
        assert work.settings.get("offline") == Setting(key="offline", value=False)


def test_evaluation(container: Container, model: ModelVersion) -> None:
    dataset = evaluation.EvalDataset(name="base", language="es", origin="propio", license="CC-BY")
    example = evaluation.EvalExample(
        dataset_id=dataset.id, claim="a", passage="b", expected_label=VerdictLabel.CONTRADICTS
    )
    run = evaluation.EvalRun(
        dataset_id=dataset.id, model_version_id=model.id, metrics={"f1": 0.8}, ran_at=NOW
    )
    document = evaluation.TestDocument(path="banco/1.pdf", expected_answers={"false": ["r1"]})
    with container.open_unit_of_work() as work:
        work.evaluation.add_dataset(dataset)
        work.evaluation.add_example(example)
        work.evaluation.add_run(run)
        work.evaluation.add_test_document(document)
        work.commit()

    with container.open_unit_of_work() as work:
        assert work.evaluation.get_dataset(dataset.id) == dataset
        assert work.evaluation.list_examples(dataset.id) == [example]
        assert work.evaluation.list_runs(dataset.id) == [run]
        assert work.evaluation.list_test_documents() == [document]


def test_without_commit_nothing_is_saved(container: Container, user: UserAccount) -> None:
    project = make_project(user.id)
    with container.open_unit_of_work() as work:
        work.projects.add(project)

    with container.open_unit_of_work() as work:
        assert work.projects.find_owned(project.id, project.owner_id) is None


def test_a_used_model_cannot_be_deleted(
    container: Container, full: FullProject, model: ModelVersion
) -> None:
    with container.engine.connect() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql("DELETE FROM model_version")


def test_deleting_the_evidence_keeps_the_verdict(container: Container, full: FullProject) -> None:
    with container.open_unit_of_work() as work:
        work.source_texts.delete(full.source_text.id)
        [verdict] = work.verdicts.list_by_claim(full.claim.id)

    assert verdict.evidence_passage_id is None


def test_versions_are_numbered_once_per_project(container: Container, full: FullProject) -> None:
    with container.open_unit_of_work() as work, pytest.raises(IntegrityError):
        work.document_versions.add(make_document_version(full.project.id, number=1))


def test_database_errors_do_not_echo_the_values(container: Container) -> None:
    title = "texto del documento"
    with container.open_unit_of_work() as work, pytest.raises(IntegrityError) as error:
        work.references.add(make_reference(uuid4(), key=title))

    assert title not in str(error.value)


def test_only_open_access_sources_are_shared(container: Container, full: FullProject) -> None:
    own = make_source_text(full.reference.id)
    with container.open_unit_of_work() as work:
        work.source_texts.add(own)
        work.commit()

    with container.engine.connect() as connection, pytest.raises(IntegrityError):
        connection.exec_driver_sql(
            "UPDATE source_text SET shared_file_id = (SELECT id FROM shared_file)"
        )
