import re
from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any
from uuid import uuid4

import pytest

from rigor.domain import evaluation
from rigor.domain.accounts import ExternalProvider, UserRole
from rigor.domain.bibliography import (
    BibliographicProvider,
    ReferenceDataSource,
    ReferenceType,
    ResolutionStatus,
    RetractionStatus,
)
from rigor.domain.citations import (
    CitationReference,
    CitationStyle,
    SpecialCheckResult,
    SpecialCheckType,
)
from rigor.domain.errors import InvalidValueError
from rigor.domain.jobs import AnalysisJob, JobStatus, JobType
from rigor.domain.operations import ExternalCacheEntry, ModelType, Setting
from rigor.domain.projects import (
    AnalysisLevel,
    DocumentFormat,
    DocumentStatus,
    ProjectStatus,
    ReferenceFile,
    ReferenceFileSource,
)
from rigor.domain.reviews import ReviewStatus, ReviewTargetType
from rigor.domain.sources import EvidenceLevel, SourceOrigin
from rigor.domain.verdicts import VerdictLabel
from support.database import REPOSITORY
from support.factories import (
    NOW,
    make_citation,
    make_claim,
    make_combined_verdict,
    make_document_version,
    make_external_identity,
    make_invitation,
    make_model,
    make_passage,
    make_project,
    make_reference,
    make_resolution,
    make_review,
    make_session,
    make_shared_file,
    make_source_text,
    make_special_check,
    make_user,
    make_verdict,
    unit_vector,
)

ID = uuid4()
NAIVE = datetime(2026, 1, 1)

ENTITIES: dict[str, Callable[[], Any]] = {
    "user": make_user,
    "identity": lambda: make_external_identity(ID),
    "invitation": lambda: make_invitation(ID),
    "session": lambda: make_session(ID),
    "project": lambda: make_project(ID),
    "version": lambda: make_document_version(ID),
    "reference": lambda: make_reference(ID),
    "resolution": lambda: make_resolution(ID),
    "shared_file": make_shared_file,
    "source_text": lambda: make_source_text(ID, make_shared_file()),
    "passage": lambda: make_passage(ID),
    "citation": lambda: make_citation(ID),
    "link": lambda: CitationReference(citation_id=ID, reference_id=ID, position=1),
    "claim": lambda: make_claim(ID),
    "special_check": lambda: make_special_check(ID),
    "verdict": lambda: make_verdict(ID, ID, ID),
    "combined_verdict": lambda: make_combined_verdict(ID),
    "review": lambda: make_review(ID, ReviewTargetType.VERDICT, ID),
    "job": lambda: AnalysisJob(document_version_id=ID, type=JobType.EXTRACTION),
    "model": make_model,
    "cache": lambda: ExternalCacheEntry(
        provider="crossref",
        query_key="k",
        response={},
        fetched_at=NOW,
        expires_at=NOW + timedelta(days=1),
    ),
    "setting": lambda: Setting(key="theme", value="dark"),
    "dataset": lambda: evaluation.EvalDataset(
        name="base", language="es", origin="propio", license="CC-BY"
    ),
    "example": lambda: evaluation.EvalExample(
        dataset_id=ID, claim="a", passage="b", expected_label=VerdictLabel.SUPPORTS
    ),
    "run": lambda: evaluation.EvalRun(dataset_id=ID, model_version_id=ID, metrics={}),
    "test_document": lambda: evaluation.TestDocument(path="banco/1.pdf", expected_answers={}),
}


@pytest.mark.parametrize(
    ("entity", "field", "value"),
    [
        ("user", "name", "  "),
        ("user", "name", "a" * 201),
        ("user", "name", "a\0b"),
        ("user", "created_at", NAIVE),
        ("user", "last_access_at", NAIVE),
        ("identity", "provider_user_id", ""),
        ("identity", "linked_at", NAIVE),
        ("invitation", "token_hash", ""),
        ("invitation", "expires_at", NAIVE),
        ("invitation", "used_at", NAIVE),
        ("session", "token_hash", ""),
        ("session", "expires_at", NAIVE),
        ("session", "created_at", NAIVE),
        ("project", "name", ""),
        ("project", "name", "a" * 201),
        ("project", "description", " "),
        ("project", "description", "a" * 2001),
        ("project", "created_at", NAIVE),
        ("project", "updated_at", NAIVE),
        ("version", "number", 0),
        ("version", "number", -1),
        ("version", "file_name", ""),
        ("version", "created_at", NAIVE),
        ("reference", "key", ""),
        ("resolution", "provider", None),
        ("resolution", "match_score", 1.01),
        ("resolution", "match_score", -0.01),
        ("resolution", "resolved_at", NAIVE),
        ("shared_file", "use_count", -1),
        ("shared_file", "created_at", NAIVE),
        ("source_text", "source", None),
        ("source_text", "source", SourceOrigin.USER_PDF),
        ("source_text", "level", EvidenceLevel.NONE),
        ("source_text", "page_count", 0),
        ("source_text", "created_at", NAIVE),
        ("passage", "page", 0),
        ("passage", "text", ""),
        ("passage", "embedding", unit_vector(0)),
        ("passage", "embedding_model_id", ID),
        ("citation", "page", 0),
        ("citation", "paragraph", 0),
        ("citation", "sentence", ""),
        ("citation", "marker", ""),
        ("citation", "quoted_text", ""),
        ("link", "position", 0),
        ("claim", "position", 0),
        ("claim", "text", ""),
        ("special_check", "expected", ""),
        ("special_check", "found", None),
        ("special_check", "result", SpecialCheckResult.NOT_FOUND),
        ("special_check", "page", 0),
        ("verdict", "confidence", 1.5),
        ("verdict", "confidence", -0.1),
        ("verdict", "confidence", float("nan")),
        ("verdict", "created_at", NAIVE),
        ("combined_verdict", "rule", ""),
        ("review", "created_at", NAIVE),
        ("job", "progress", 101),
        ("job", "progress", -1),
        ("job", "started_at", NAIVE),
        ("job", "finished_at", NAIVE),
        ("model", "name", ""),
        ("model", "version", ""),
        ("model", "created_at", NAIVE),
        ("cache", "provider", ""),
        ("cache", "query_key", ""),
        ("cache", "fetched_at", NAIVE),
        ("cache", "expires_at", NOW),
        ("setting", "key", ""),
        ("dataset", "name", ""),
        ("dataset", "language", ""),
        ("dataset", "origin", ""),
        ("dataset", "license", ""),
        ("example", "claim", ""),
        ("example", "passage", ""),
        ("run", "ran_at", NAIVE),
        ("test_document", "path", ""),
    ],
)
def test_rejects_invalid_values(entity: str, field: str, value: object) -> None:
    valid = ENTITIES[entity]()

    with pytest.raises(InvalidValueError):
        replace(valid, **{field: value})


@pytest.mark.parametrize("confidence", [0, 0.5, 1])
def test_accepts_the_limits_of_confidence(confidence: float) -> None:
    assert replace(make_verdict(ID, ID, ID), confidence=confidence).confidence == confidence


def test_reference_file_requires_a_time_zone() -> None:
    version = make_document_version(ID)

    with pytest.raises(InvalidValueError, match="zona horaria"):
        ReferenceFile(
            document_version_id=ID,
            source=ReferenceFileSource.RIS,
            file_path=version.file_path,
            sha256=version.sha256,
            created_at=NAIVE,
        )


def test_a_quotation_is_a_citation_with_quoted_text() -> None:
    citation = make_citation(ID)

    assert citation.is_quotation
    assert not replace(citation, quoted_text=None).is_quotation


def test_secrets_are_hidden_when_printed() -> None:
    assert "hash-de-prueba" not in repr(make_user())
    assert "hash-de-sesion" not in repr(make_session(ID))
    assert "hash-de-invitacion" not in repr(make_invitation(ID))


@pytest.mark.parametrize(
    "enumeration",
    [
        AnalysisLevel,
        BibliographicProvider,
        CitationStyle,
        DocumentFormat,
        DocumentStatus,
        EvidenceLevel,
        ExternalProvider,
        JobStatus,
        JobType,
        ModelType,
        ProjectStatus,
        ReferenceDataSource,
        ReferenceFileSource,
        ReferenceType,
        ResolutionStatus,
        RetractionStatus,
        ReviewStatus,
        ReviewTargetType,
        SourceOrigin,
        SpecialCheckResult,
        SpecialCheckType,
        UserRole,
        VerdictLabel,
    ],
)
def test_enumeration_values_are_in_the_glossary(enumeration: type[StrEnum]) -> None:
    glossary = (REPOSITORY / "docs" / "glossary.md").read_text(encoding="utf-8")
    documented = set(re.findall(r"`([a-z_]+)`", glossary))

    assert {member.value for member in enumeration} <= documented
