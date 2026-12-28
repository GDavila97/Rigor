from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from ipaddress import IPv4Address
from uuid import UUID, uuid4

from rigor.domain.accounts import (
    ExternalIdentity,
    ExternalProvider,
    Invitation,
    Session,
    UserAccount,
    UserRole,
)
from rigor.domain.bibliography import (
    BibliographicProvider,
    FieldDifference,
    Reference,
    ReferenceDataSource,
    ReferenceResolution,
    ReferenceType,
    ResolutionStatus,
    RetractionStatus,
)
from rigor.domain.citations import (
    Citation,
    CitationReference,
    CitationStyle,
    Claim,
    SpecialCheck,
    SpecialCheckResult,
    SpecialCheckType,
)
from rigor.domain.jobs import AnalysisJob, Checkpoint, JobType
from rigor.domain.operations import ModelType, ModelVersion
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentVersion,
    Project,
    ReferenceFile,
    ReferenceFileSource,
)
from rigor.domain.reviews import ReviewStatus, ReviewTarget, ReviewTargetType, UserReview
from rigor.domain.sources import EvidenceLevel, Passage, SharedFile, SourceOrigin, SourceText
from rigor.domain.values import EmailAddress, Sha256, StoragePath, TextSpan
from rigor.domain.verdicts import CombinedVerdict, Verdict, VerdictLabel, VerdictTrace
from rigor.ports.unit_of_work import UnitOfWork

DIMENSION = 768
NOW = datetime(2026, 1, 15, 12, 30, tzinfo=UTC)


def sha256(seed: int = 0) -> Sha256:
    return Sha256(f"{seed:064x}")


def unit_vector(axis: int) -> tuple[float, ...]:
    return tuple(1.0 if index == axis else 0.0 for index in range(DIMENSION))


def make_user(email: str = "persona@example.org", role: UserRole = UserRole.ADMIN) -> UserAccount:
    return UserAccount(
        name="Persona de Prueba",
        email=EmailAddress(email),
        password_hash="hash-de-prueba",
        role=role,
        created_at=NOW,
        last_access_at=NOW,
    )


def make_external_identity(user_id: UUID) -> ExternalIdentity:
    return ExternalIdentity(
        user_id=user_id,
        provider=ExternalProvider.GITHUB,
        provider_user_id="1234",
        email_verified=True,
        linked_at=NOW,
    )


def make_invitation(user_id: UUID) -> Invitation:
    return Invitation(
        email=EmailAddress("invitada@example.org"),
        role=UserRole.MEMBER,
        token_hash="hash-de-invitacion",
        created_by=user_id,
        expires_at=NOW + timedelta(days=7),
    )


def make_session(user_id: UUID) -> Session:
    return Session(
        user_id=user_id,
        token_hash="hash-de-sesion",
        expires_at=NOW + timedelta(hours=8),
        ip=IPv4Address("127.0.0.1"),
        user_agent="pytest",
        created_at=NOW,
        last_seen_at=NOW,
    )


def make_model(model_type: ModelType = ModelType.EMBEDDINGS) -> ModelVersion:
    return ModelVersion(
        name="modelo-de-prueba",
        type=model_type,
        version="1",
        path="modelos/prueba",
        metrics={"recall_at_20": 0.9},
        is_active=True,
        created_at=NOW,
    )


def make_project(owner_id: UUID, name: str = "Tesis") -> Project:
    return Project(name=name, owner_id=owner_id, created_at=NOW, updated_at=NOW)


def make_document_version(project_id: UUID, number: int = 1) -> DocumentVersion:
    return DocumentVersion(
        project_id=project_id,
        number=number,
        file_name="tesis.pdf",
        format=DocumentFormat.PDF,
        sha256=sha256(),
        file_path=StoragePath(f"projects/{project_id}/documento.pdf"),
        analysis_level=AnalysisLevel.STANDARD,
        created_at=NOW,
    )


def make_reference(document_version_id: UUID, key: str = "moreno2021") -> Reference:
    return Reference(
        document_version_id=document_version_id,
        position=1,
        key=key,
        original_text="Moreno, A. (2021). Un estudio.",
        data_source=ReferenceDataSource.DOCUMENT,
        title="Un estudio",
        authors=("Moreno, A.", "Ibarra, L."),
        year=2021,
        venue="Revista de Pruebas",
        volume="4",
        pages="10-20",
        doi="10.0000/prueba",
        isbn="978-0-00-000000-0",
        url="https://example.org/estudio",
        abstract="Resumen del estudio.",
        type=ReferenceType.ARTICLE,
    )


def make_resolution(reference_id: UUID) -> ReferenceResolution:
    return ReferenceResolution(
        reference_id=reference_id,
        status=ResolutionStatus.MISMATCHED,
        provider=BibliographicProvider.CROSSREF,
        external_id="10.0000/prueba",
        match_score=0.87,
        found_record={"title": "Un estudio", "year": 2020},
        differences=(FieldDifference(field="year", given=2021, found=2020),),
        retraction_status=RetractionStatus.CORRECTED,
        retraction_date=date(2024, 5, 1),
        published_version_doi="10.0000/final",
        resolved_at=NOW,
    )


def make_shared_file(seed: int = 1) -> SharedFile:
    return SharedFile(
        sha256=sha256(seed), file_path=StoragePath(f"shared/{uuid4()}.pdf"), created_at=NOW
    )


def make_source_text(reference_id: UUID, shared: SharedFile | None = None) -> SourceText:
    return SourceText(
        reference_id=reference_id,
        shared_file_id=shared.id if shared else None,
        level=EvidenceLevel.FULL_TEXT,
        source=SourceOrigin.OPEN_ACCESS if shared else SourceOrigin.USER_PDF,
        origin_url="https://example.org/estudio.pdf",
        file_path=shared.file_path if shared else StoragePath("projects/p/fuente.pdf"),
        extracted_text_path=StoragePath("projects/p/fuente.txt"),
        sha256=sha256(1),
        page_count=12,
        language="es",
        created_at=NOW,
    )


def make_passage(
    source_text_id: UUID,
    *,
    text: str = "El efecto fue moderado.",
    embedding: tuple[float, ...] | None = None,
    embedding_model_id: UUID | None = None,
) -> Passage:
    return Passage(
        source_text_id=source_text_id,
        page=3,
        span=TextSpan(100, 124),
        text=text,
        embedding=embedding,
        embedding_model_id=embedding_model_id,
    )


def make_citation(document_version_id: UUID) -> Citation:
    return Citation(
        document_version_id=document_version_id,
        page=5,
        paragraph=2,
        span=TextSpan(40, 90),
        sentence="El efecto fue «moderado» (Moreno, 2021).",
        marker="(Moreno, 2021)",
        style=CitationStyle.AUTHOR_YEAR,
        quoted_text="moderado",
        cited_page="11",
    )


def make_claim(citation_id: UUID) -> Claim:
    return Claim(
        citation_id=citation_id,
        position=1,
        text="El efecto fue moderado.",
        figures=({"value": 12.5, "unit": "%"},),
    )


def make_special_check(claim_id: UUID) -> SpecialCheck:
    return SpecialCheck(
        claim_id=claim_id,
        type=SpecialCheckType.QUOTATION,
        expected="moderado",
        found="moderado",
        result=SpecialCheckResult.MATCH,
        page=3,
    )


def make_verdict(
    claim_id: UUID, reference_id: UUID, model_id: UUID, passage_id: UUID | None = None
) -> Verdict:
    return Verdict(
        claim_id=claim_id,
        reference_id=reference_id,
        label=VerdictLabel.PARTIALLY_SUPPORTS,
        confidence=0.75,
        evidence_passage_id=passage_id,
        evidence_level=EvidenceLevel.FULL_TEXT,
        explanation="La fuente matiza el efecto.",
        model_version_id=model_id,
        created_at=NOW,
    )


def make_trace(verdict_id: UUID) -> VerdictTrace:
    return VerdictTrace(
        verdict_id=verdict_id,
        steps=({"name": "search", "seconds": 0.2},),
        candidates=({"passage": 1, "score": 0.8},),
        internals_path=StoragePath("projects/p/internos.npz"),
        layer_summary=({"layer": 1, "supports": 0.3},),
    )


def make_combined_verdict(citation_id: UUID) -> CombinedVerdict:
    return CombinedVerdict(
        citation_id=citation_id, label=VerdictLabel.SUPPORTS, rule="al menos una la respalda"
    )


def make_review(user_id: UUID, target_type: ReviewTargetType, target_id: UUID) -> UserReview:
    return UserReview(
        user_id=user_id,
        target=ReviewTarget(type=target_type, id=target_id),
        status=ReviewStatus.INCORRECT,
        corrected_label=VerdictLabel.SUPPORTS,
        note="La fuente sí lo dice en la página 4.",
        allows_training=True,
        created_at=NOW,
    )


@dataclass(frozen=True, slots=True)
class FullProject:
    project: Project
    document_version: DocumentVersion
    reference_file: ReferenceFile
    reference: Reference
    resolution: ReferenceResolution
    shared_file: SharedFile
    source_text: SourceText
    passage: Passage
    citation: Citation
    link: CitationReference
    claim: Claim
    special_check: SpecialCheck
    verdict: Verdict
    trace: VerdictTrace
    combined_verdict: CombinedVerdict
    reviews: tuple[UserReview, ...]
    job: AnalysisJob


def add_full_project(work: UnitOfWork, owner_id: UUID, model_id: UUID) -> FullProject:
    """Agrega un proyecto con al menos una fila en cada tabla que depende de él."""
    project = make_project(owner_id)
    version = make_document_version(project.id)
    reference_file = ReferenceFile(
        document_version_id=version.id,
        source=ReferenceFileSource.BIBTEX,
        file_path=StoragePath("projects/p/referencias.bib"),
        sha256=sha256(2),
        created_at=NOW,
    )
    reference = make_reference(version.id)
    resolution = make_resolution(reference.id)
    work.projects.add(project)
    work.document_versions.add(version)
    work.document_versions.add_reference_file(reference_file)
    work.references.add(reference)
    work.references.add_resolution(resolution)

    shared_file = work.shared_files.acquire(make_shared_file())
    source_text = make_source_text(reference.id, shared_file)
    passage = make_passage(source_text.id, embedding=unit_vector(0), embedding_model_id=model_id)
    work.source_texts.add(source_text)
    work.source_texts.add_passages([passage])

    citation = make_citation(version.id)
    link = CitationReference(citation_id=citation.id, reference_id=reference.id, position=1)
    claim = make_claim(citation.id)
    special_check = make_special_check(claim.id)
    work.citations.add(citation)
    work.citations.add_reference(link)
    work.citations.add_claim(claim)
    work.citations.add_special_check(special_check)

    verdict = make_verdict(claim.id, reference.id, model_id, passage.id)
    trace = make_trace(verdict.id)
    combined_verdict = make_combined_verdict(citation.id)
    work.verdicts.add(verdict)
    work.verdicts.add_trace(trace)
    work.verdicts.add_combined(combined_verdict)

    reviews = (
        make_review(owner_id, ReviewTargetType.VERDICT, verdict.id),
        make_review(owner_id, ReviewTargetType.REFERENCE_RESOLUTION, resolution.id),
        make_review(owner_id, ReviewTargetType.CITATION, citation.id),
    )
    for review in reviews:
        work.user_reviews.add(review)

    job = AnalysisJob(
        document_version_id=version.id,
        type=JobType.EXTRACTION,
        checkpoint=Checkpoint(results={"read": {"pages": 12}}),
        progress=50,
    )
    work.analysis_jobs.add(job)
    return FullProject(
        project=project,
        document_version=version,
        reference_file=reference_file,
        reference=reference,
        resolution=resolution,
        shared_file=shared_file,
        source_text=source_text,
        passage=passage,
        citation=citation,
        link=link,
        claim=claim,
        special_check=special_check,
        verdict=verdict,
        trace=trace,
        combined_verdict=combined_verdict,
        reviews=reviews,
        job=job,
    )
