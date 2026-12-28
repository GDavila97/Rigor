"""El banco mide la extracción con documentos cuyas citas se conocen de antemano."""

import json
import os
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path

import pytest

from extraction_bank import __main__ as command
from extraction_bank.evaluation import Result, Score, evaluate
from extraction_bank.variants import BankDocument, Variant, build_variants, extract, measure
from rigor.adapters.documents.grobid import GrobidClient
from rigor.ports.extractor import ExtractionError, ExtractionFailure
from support.documents import EMPTY_PDF, RecordedGrobid

NAMES = ("en-numeric", "es-autor-anio", "es-varias-claves")
EXTENSIONS = (".docx", "-zotero.docx", ".zip", ".pdf")
GROBID_TIMEOUT_SECONDS = 180


@pytest.fixture(scope="module")
def bank() -> Sequence[BankDocument]:
    return list(build_variants())


@pytest.fixture(scope="module")
def grobid() -> GrobidClient:
    url = os.environ.get("TEST_GROBID_URL")
    if not url:
        pytest.skip("TEST_GROBID_URL no está definida")
    return GrobidClient(url, timeout_seconds=GROBID_TIMEOUT_SECONDS)


def is_perfect(score: Score) -> bool:
    return score.correct == score.found == score.expected > 0


def pick(bank: Sequence[BankDocument], name: str, kind: Variant) -> BankDocument:
    return next(item for item in bank if (item.name, item.kind) == (name, kind))


def check_pdf(name: str, result: Result) -> None:
    assert is_perfect(result.references)
    assert is_perfect(result.quotations)
    # GROBID no devuelve la nota al pie de este documento, que contiene una cita.
    lost = 1 if name == "es-autor-anio" else 0
    for score in (result.citations, result.links):
        assert (score.found, score.expected - score.correct) == (score.correct, lost)


@pytest.mark.parametrize("kind", [Variant.DOCX, Variant.DOCX_ZOTERO, Variant.LATEX])
@pytest.mark.parametrize("name", NAMES)
def test_everything_is_found_without_extras(
    bank: Sequence[BankDocument], name: str, kind: Variant
) -> None:
    result = measure(pick(bank, name, kind))

    assert is_perfect(result.citations)
    assert is_perfect(result.references)
    assert is_perfect(result.links)
    assert is_perfect(result.quotations)


@pytest.mark.parametrize("name", NAMES)
def test_pdf_with_recorded_answers(bank: Sequence[BankDocument], name: str) -> None:
    check_pdf(name, measure(pick(bank, name, Variant.PDF), RecordedGrobid.load(name)))


@pytest.mark.grobid
@pytest.mark.parametrize("name", NAMES)
def test_pdf_with_grobid(bank: Sequence[BankDocument], grobid: GrobidClient, name: str) -> None:
    item = pick(bank, name, Variant.PDF)

    check_pdf(name, measure(item, grobid))
    assert all(citation.page for citation in extract(item, grobid).citations)


@pytest.mark.grobid
def test_grobid_rejects_a_damaged_pdf(grobid: GrobidClient) -> None:
    with pytest.raises(ExtractionError) as error:
        grobid.process(BytesIO(EMPTY_PDF))

    assert error.value.failure is ExtractionFailure.UNREADABLE


def test_a_pdf_needs_a_service(bank: Sequence[BankDocument]) -> None:
    with pytest.raises(ValueError, match="necesitan GROBID"):
        measure(pick(bank, "en-numeric", Variant.PDF))


def test_errors_lower_the_score(bank: Sequence[BankDocument]) -> None:
    numeric, spanish = (pick(bank, name, Variant.DOCX) for name in NAMES[:2])

    result = evaluate(extract(numeric), spanish.answers)

    for score in (result.citations, result.references, result.links, result.quotations):
        assert score.correct == 0
        assert (score.precision, score.recall) == (0, 0)


def test_generates_every_document_with_its_answers(tmp_path: Path) -> None:
    command.main(["generate", "--output", str(tmp_path)])

    documents = {f"{name}{extension}" for name in NAMES for extension in EXTENSIONS}
    answers = {f"{name}.answers.json" for name in documents}
    assert {path.name for path in tmp_path.iterdir()} == documents | answers
    content = json.loads((tmp_path / "es-autor-anio.docx.answers.json").read_text())
    assert any(citation["unlisted"] == ["villaseca2018"] for citation in content["citations"])


def test_reports_without_grobid(capsys: pytest.CaptureFixture[str]) -> None:
    command.main(["evaluate"])

    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 2 + 3 * len(NAMES) + 3
    assert not any("| pdf |" in line for line in lines)
    assert lines[-1].startswith("| total | latex | 1.00 / 1.00")
