"""Del archivo subido a las citas y referencias guardadas, con las correcciones de la persona."""

import asyncio
import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx2 import Response
from sqlalchemy import text
from starlette.requests import Request

from rigor.adapters.documents.docx import DocxExtractor
from rigor.adapters.documents.grobid import PdfExtractor
from rigor.adapters.documents.latex import LatexExtractor
from rigor.api.dependencies import CSRF_HEADER
from rigor.api.documents import MAX_UPLOAD_BYTES
from rigor.api.main import MAX_BODY_BYTES
from rigor.application.uploads import DEFAULT_LIMITS, MEBIBYTE
from rigor.bootstrap import Container
from rigor.config import Settings
from rigor.domain.accounts import UserAccount
from rigor.domain.extraction.model import RawDocument, RawParagraph
from rigor.domain.projects import DocumentFormat, DocumentStatus
from rigor.logs import configure_logging
from rigor.pipeline import extraction as extraction_pipeline
from rigor.ports.extractor import (
    ExtractionError,
    ExtractionFailure,
    Extractor,
    Extractors,
    SourceDocument,
)
from support.api import Browser, open_browser
from support.documents import (
    EMPTY_PDF,
    MORENO,
    RecordedGrobid,
    make_docx,
    make_zip,
    paragraph,
    zotero,
)
from support.workers import create_test_worker, drain

pytestmark = pytest.mark.integration

LATEX = (
    "\\begin{document}El efecto es leve \\cite{a,falta}. Se confirmó \\cite{b}."
    " Un ejemplo con \\cite{b}. \\nocite{c}\\end{document}"
)
BIB = (
    "@article{a, title={Uno}, author={Moreno, Ana}, year=2021}\n"
    "@article{b, title={Dos}, author={Ruiz, Luis}, year=2022}\n"
    "@book{c, title={Tres}, author={Soto, Eva}, year=2023}\n"
)
NEW_REFERENCE = {"title": "Un hallazgo", "type": "article", "authors": ["Villa, M."], "year": 2018}

type Json = Any


@dataclass(slots=True)
class FakeExtractor:
    """Falla lo que se le pida y después lee un documento de una frase."""

    failures: list[Exception] = field(default_factory=list)
    text: str = "Texto del documento."
    reads: int = 0

    def read(self, _document: SourceDocument) -> RawDocument:
        self.reads += 1
        if self.failures:
            raise self.failures.pop(0)
        return RawDocument(format=DocumentFormat.PDF, paragraphs=(RawParagraph(text=self.text),))


@dataclass(slots=True)
class Workspace:
    browser: Browser
    settings: Settings
    container: Container
    project_id: str
    extractors: Extractors = field(
        default_factory=lambda: {
            DocumentFormat.DOCX: DocxExtractor(),
            DocumentFormat.LATEX: LatexExtractor(),
            DocumentFormat.PDF: PdfExtractor(RecordedGrobid.load("en-numeric")),
        }
    )

    def upload(self, name: str, content: bytes | str, **options: Any) -> Response:  # noqa: ANN401
        return upload(self.browser, self.project_id, name, content, **options)

    def work(self) -> None:
        asyncio.run(
            drain(create_test_worker(self.settings, self.container, extractors=self.extractors))
        )

    def extract(self, name: str, content: bytes | str, **options: Any) -> str:  # noqa: ANN401
        """Sube, extrae y devuelve la ruta del documento."""
        created = self.upload(name, content, **options)
        assert created.status_code == 201, created.text
        self.work()
        return f"/documents/{created.json()['id']}"

    def extract_latex(self) -> str:
        return self.extract("tesis.tex", LATEX, references=("refs.bib", BIB))

    def use_pdf(self, extractor: Extractor) -> None:
        self.extractors = {**self.extractors, DocumentFormat.PDF: extractor}

    def get(self, path: str, **params: object) -> Json:
        response = self.browser.get(path, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    def citations(self, document: str, **params: object) -> Json:
        return self.get(f"{document}/citations", **params)["items"]

    def references(self, document: str, **params: object) -> Json:
        return self.get(f"{document}/references", **params)["items"]

    def totals(self, document: str) -> Json:
        return self.get(f"{document}/extraction")["totals"]

    def change(self, method: str, path: str, data: object = None) -> Json:
        response = self.browser.send(method, path, data)
        assert response.status_code in {200, 201, 202, 204}, response.text
        return response.json() if response.content else None

    def repeat(self, document: str) -> None:
        self.change("POST", f"{document}/extraction")
        self.work()

    def files(self) -> set[str]:
        root = self.settings.data_dir
        return {path.suffix for path in root.rglob("*") if path.is_file()}

    def count_files(self) -> int:
        return sum(path.is_file() for path in self.settings.data_dir.rglob("*"))


def upload(
    browser: Browser,
    project_id: str,
    name: str,
    content: bytes | str,
    *,
    references: tuple[str, bytes | str] | None = None,
    data: Mapping[str, str] | None = None,
) -> Response:
    files = {"file": (name, content)}
    if references:
        files["references"] = references
    return browser.client.post(
        f"/projects/{project_id}/documents", files=files, data=data, headers=browser.csrf()
    )


@pytest.fixture
def owner(app: FastAPI, member: UserAccount) -> Iterator[Browser]:
    with open_browser(app) as browser:
        browser.log_in(member.email.value)
        yield browser


@pytest.fixture
def stranger(app: FastAPI, admin: UserAccount) -> Iterator[Browser]:
    with open_browser(app) as browser:
        browser.log_in(admin.email.value)
        yield browser


@pytest.fixture
def workspace(owner: Browser, settings: Settings, container: Container) -> Workspace:
    project_id = owner.post("/projects", {"name": "Tesis"}).json()["id"]
    return Workspace(owner, settings, container, project_id)


def test_from_the_upload_to_the_confirmation(workspace: Workspace) -> None:
    created = workspace.upload(
        "Mi tesis.tex", LATEX, references=("refs.bib", BIB), data={"analysis_level": "full"}
    )
    document = f"/documents/{created.json()['id']}"

    assert created.status_code == 201
    assert created.json() == workspace.get(document)
    assert workspace.get(f"/projects/{workspace.project_id}/documents") == [created.json()]
    assert (created.json()["number"], created.json()["file_name"]) == (1, "Mi tesis.tex")
    assert (created.json()["format"], created.json()["analysis_level"]) == ("latex", "full")
    waiting = workspace.get(f"{document}/extraction")
    assert (waiting["document_status"], waiting["totals"]) == ("uploaded", None)
    assert (waiting["job"]["status"], waiting["job"]["error"]) == ("queued", None)

    workspace.work()

    extracted = workspace.get(f"{document}/extraction")
    assert (extracted["document_status"], extracted["warnings"]) == ("extracted", [])
    assert (extracted["job"]["status"], extracted["job"]["progress"]) == ("completed", 100)
    assert extracted["totals"] == {
        "citations": 3,
        "linked_citations": 2,
        "unlinked_citations": 1,
        "references": 3,
        "uncited_references": 1,
        "confidence": pytest.approx(2.5 / 3),
    }
    first, *_others = workspace.citations(document)
    assert (first["marker"], first["style"]) == ("\\cite{a,falta}", "latex")
    assert first["sentence"] == "El efecto es leve \\cite{a,falta}."
    assert first["missing_keys"] == ["falta"]
    [link] = first["links"]
    assert (link["reference_key"], link["confidence"], link["origin"]) == ("a", 1, "extraction")
    references = workspace.references(document)
    assert [(item["key"], item["citation_count"]) for item in references] == [
        ("a", 1),
        ("b", 2),
        ("c", 0),
    ]
    assert references[0]["authors"] == ["Moreno, Ana"]

    confirmed = workspace.change("POST", f"{document}/confirmation")
    assert confirmed["document_status"] == "confirmed"
    assert workspace.files() == {".tex", ".bib", ".json"}


def test_the_extracted_text_matches_the_positions(workspace: Workspace) -> None:
    document = workspace.extract_latex()

    [stored] = workspace.settings.data_dir.rglob("*.json")
    paragraphs = json.loads(stored.read_text())["paragraphs"]
    full = "\n".join(item["text"] for item in paragraphs)
    assert paragraphs[0].keys() == {"text", "kind", "page", "start"}
    for citation in workspace.citations(document):
        assert full[citation["start"] : citation["end"]] == citation["marker"]


def test_docx_zip_and_pdf(workspace: Workspace) -> None:
    body = paragraph("Se confirmó ", zotero("(Moreno, 2021)", MORENO), ".")
    docx = workspace.extract("tesis.docx", make_docx(body))
    project = workspace.extract("Tesis.ZIP", make_zip({"main.tex": LATEX, "refs.bib": BIB}))
    pdf = workspace.extract("articulo.pdf", EMPTY_PDF)

    assert workspace.totals(docx)["linked_citations"] == 1
    assert workspace.totals(project)["references"] == 0
    assert workspace.get(f"{project}/extraction")["warnings"] == ["bibliography_not_found"]
    assert (workspace.totals(pdf)["citations"], workspace.totals(pdf)["references"]) == (9, 9)
    assert all(citation["page"] for citation in workspace.citations(pdf))
    versions = workspace.get(f"/projects/{workspace.project_id}/documents")
    assert [version["number"] for version in versions] == [3, 2, 1]


def test_lists_are_paginated(workspace: Workspace) -> None:
    document = workspace.extract("articulo.pdf", EMPTY_PDF)

    page = workspace.get(f"{document}/citations", limit=4, offset=8)
    references = workspace.get(f"{document}/references", limit=2, offset=1)

    assert (len(page["items"]), page["total"]) == (1, 9)
    assert ([item["position"] for item in references["items"]], references["total"]) == ([2, 3], 9)
    for query in ({"limit": 0}, {"limit": 201}, {"offset": -1}, {"otro": 1}, {"dismissed": "x"}):
        response = workspace.browser.get(f"{document}/citations", params=query)
        assert response.status_code == 422, query


def test_corrections_survive_another_extraction(workspace: Workspace) -> None:
    document = workspace.extract_latex()
    first, second, third = workspace.citations(document)
    a, b, _c = workspace.references(document)

    added = workspace.change("POST", f"{document}/references", NEW_REFERENCE)
    workspace.change("PUT", f"{document}/citations/{first['id']}/references/{added['id']}")
    workspace.change("DELETE", f"{document}/citations/{second['id']}/references/{b['id']}")
    workspace.change("PUT", f"{document}/citations/{third['id']}/dismissal")
    edited = workspace.change(
        "PUT", f"{document}/references/{a['id']}", {"title": "Uno, corregido", "type": "book"}
    )

    def state() -> Json:
        return (
            workspace.citations(document),
            workspace.citations(document, dismissed=True),
            workspace.references(document),
            workspace.totals(document),
        )

    before = state()
    workspace.repeat(document)

    assert state() == before
    citations, dismissed, references, totals = before
    assert (added["key"], added["data_source"], added["position"]) == ("villa2018", "user", 4)
    assert edited["corrected_at"] is not None
    assert (edited["authors"], edited["key"]) == ([], "a")
    assert references[0]["title"] == "Uno, corregido"
    assert [(link["reference_key"], link["origin"]) for link in citations[0]["links"]] == [
        ("a", "extraction"),
        ("villa2018", "user"),
    ]
    # El enlace nuevo cubre la única referencia que faltaba.
    assert (citations[0]["missing_keys"], citations[1]["links"]) == ([], [])
    assert citations[0]["corrected_at"] is not None
    assert [item["id"] for item in dismissed] == [third["id"]]
    assert totals == {
        "citations": 2,
        "linked_citations": 1,
        "unlinked_citations": 1,
        "references": 4,
        "uncited_references": 2,
        "confidence": 1,
    }
    # Solo queda el texto de la última extracción.
    assert len(list(workspace.settings.data_dir.rglob("*.json"))) == 1


def test_dismissals_can_be_undone(workspace: Workspace) -> None:
    document = workspace.extract_latex()
    before = workspace.totals(document)
    [_first, second, _third] = workspace.citations(document)
    [_a, b, _c] = workspace.references(document)
    paths = [f"{document}/citations/{second['id']}", f"{document}/references/{b['id']}"]

    for path in paths:
        workspace.change("PUT", f"{path}/dismissal")
    dismissed = workspace.totals(document)
    linking = workspace.browser.send("PUT", f"{paths[0]}/references/{b['id']}")
    hidden = workspace.references(document, dismissed=True)
    remaining = workspace.citations(document)
    for path in paths:
        workspace.change("DELETE", f"{path}/dismissal")

    assert (dismissed["citations"], dismissed["references"]) == (2, 2)
    # La cita que solo apuntaba a la referencia descartada se queda sin enlace.
    assert (dismissed["linked_citations"], remaining[1]["links"]) == (0, [])
    assert [item["key"] for item in hidden] == ["b"]
    assert linking.status_code == 409
    assert workspace.totals(document) == before


def test_a_correction_asks_for_confirmation_again(workspace: Workspace) -> None:
    document = workspace.extract_latex()
    workspace.change("POST", f"{document}/confirmation")

    workspace.change("POST", f"{document}/references", NEW_REFERENCE)
    after_correction = workspace.get(document)["status"]
    workspace.change("POST", f"{document}/confirmation")
    workspace.repeat(document)

    assert after_correction == "extracted"
    assert workspace.get(document)["status"] == "extracted"


def test_a_link_says_which_missing_reference_it_covers(workspace: Workspace) -> None:
    document = workspace.extract(
        "tesis.tex",
        "\\begin{document}Uno \\cite{x,y}.\\end{document}",
        references=("refs.bib", BIB.replace("{c,", "{z,") + "@book{x1, title={X}}"),
    )
    added = workspace.change("POST", f"{document}/references", NEW_REFERENCE)
    again = workspace.change("POST", f"{document}/references", NEW_REFERENCE)
    [citation] = workspace.citations(document)
    path = f"{document}/citations/{citation['id']}/references"

    workspace.change("PUT", f"{path}/{added['id']}")
    unknown = workspace.browser.send("PUT", f"{path}/{added['id']}", {"missing_key": "z"})
    unspecified = workspace.citations(document)[0]
    workspace.change("PUT", f"{path}/{added['id']}", {"missing_key": "y"})

    assert again["key"] == "villa2018-2"
    assert unspecified["missing_keys"] == ["x", "y"]
    assert unknown.status_code == 422
    assert unknown.json()["fields"][0]["field"] == "missing_key"
    assert workspace.citations(document)[0]["missing_keys"] == ["x"]
    assert len(workspace.citations(document)[0]["links"]) == 1


def test_corrections_name_what_does_not_exist(workspace: Workspace) -> None:
    document = workspace.extract_latex()
    other = workspace.extract_latex()
    [first, *_] = workspace.citations(document)
    [*_, c] = workspace.references(document)
    foreign = workspace.references(other)[0]
    citation = f"{document}/citations/{first['id']}"

    for method, path, data in (
        ("PUT", f"{document}/citations/{uuid4()}/dismissal", None),
        ("PUT", f"{document}/references/{uuid4()}/dismissal", None),
        # Una referencia de otro documento, aunque sea de la misma persona.
        ("PUT", f"{citation}/references/{foreign['id']}", None),
        ("DELETE", f"{citation}/references/{c['id']}", None),
        ("PUT", f"{document}/references/{foreign['id']}", NEW_REFERENCE),
    ):
        assert workspace.browser.send(method, path, data).status_code == 404, path


@pytest.mark.parametrize(
    ("changed", "name"),
    [
        ({"title": " "}, "title"),
        ({"title": "x" * 1_001}, "title"),
        ({"year": 0}, "year"),
        ({"year": 10_000}, "year"),
        ({"authors": [""]}, "authors"),
        ({"authors": ["x"] * 201}, "authors"),
        ({"url": "javascript:alert(1)"}, "url"),
        ({"type": "otro"}, "type"),
        ({"key": "a"}, "key"),
    ],
)
def test_reference_data_is_validated(
    workspace: Workspace, changed: Mapping[str, object], name: str
) -> None:
    response = workspace.browser.post(
        f"/documents/{uuid4()}/references", {**NEW_REFERENCE, **changed}
    )

    assert response.status_code == 422
    assert response.json()["fields"][0]["field"].startswith(name)


def test_the_number_of_references_is_limited(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    document = workspace.extract_latex()
    monkeypatch.setattr("rigor.application.corrections.MAX_REFERENCES", 3)

    response = workspace.browser.post(f"{document}/references", NEW_REFERENCE)

    assert response.status_code == 409


def test_documents_of_another_person_do_not_seem_to_exist(
    workspace: Workspace, stranger: Browser
) -> None:
    document = workspace.extract_latex()
    citation = workspace.citations(document)[0]["id"]
    reference = workspace.references(document)[0]["id"]
    before = workspace.citations(document), workspace.references(document)
    operations = [
        ("GET", "", None),
        ("GET", "/extraction", None),
        ("POST", "/extraction", None),
        ("POST", "/confirmation", None),
        ("GET", "/citations", None),
        ("GET", "/references", None),
        ("POST", "/references", NEW_REFERENCE),
        ("PUT", f"/references/{reference}", NEW_REFERENCE),
        ("PUT", f"/references/{reference}/dismissal", None),
        ("DELETE", f"/references/{reference}/dismissal", None),
        ("PUT", f"/citations/{citation}/dismissal", None),
        ("DELETE", f"/citations/{citation}/dismissal", None),
        ("PUT", f"/citations/{citation}/references/{reference}", None),
        ("DELETE", f"/citations/{citation}/references/{reference}", None),
    ]

    headers = stranger.csrf()
    for method, path, data in operations:
        foreign, missing = (
            stranger.client.request(method, f"{base}{path}", json=data, headers=headers)
            for base in (document, f"/documents/{uuid4()}")
        )
        assert foreign.status_code == missing.status_code == 404, path
        assert foreign.text == missing.text
    project = f"/projects/{workspace.project_id}/documents"
    assert stranger.get(project).status_code == 404
    assert upload(stranger, workspace.project_id, "t.tex", LATEX).status_code == 404

    assert (workspace.citations(document), workspace.references(document)) == before
    assert workspace.count_files() == 3


def test_an_own_document_does_not_open_the_items_of_another(
    workspace: Workspace, stranger: Browser, settings: Settings, container: Container
) -> None:
    document = workspace.extract_latex()
    before = workspace.citations(document), workspace.references(document)
    project = stranger.post("/projects", {"name": "Otra"}).json()["id"]
    other = Workspace(stranger, settings, container, project)
    own = other.extract_latex()
    own_before = other.citations(own), other.references(own)
    (citation, own_citation), (reference, own_reference) = (
        [listed[kind][0]["id"] for listed in (before, own_before)] for kind in (0, 1)
    )

    operations = [
        ("PUT", f"/references/{reference}", NEW_REFERENCE),
        ("PUT", f"/references/{reference}/dismissal", None),
        ("DELETE", f"/references/{reference}/dismissal", None),
        ("PUT", f"/citations/{citation}/dismissal", None),
        ("DELETE", f"/citations/{citation}/dismissal", None),
        ("PUT", f"/citations/{citation}/references/{own_reference}", None),
        ("PUT", f"/citations/{own_citation}/references/{reference}", None),
        ("DELETE", f"/citations/{citation}/references/{reference}", None),
    ]
    for method, path, data in operations:
        assert stranger.send(method, f"{own}{path}", data).status_code == 404, path

    assert (workspace.citations(document), workspace.references(document)) == before
    assert (other.citations(own), other.references(own)) == own_before


@pytest.mark.parametrize(
    ("name", "content", "options", "name_of_field"),
    [
        ("tesis.odt", b"PK\x03\x04", {}, "file"),
        ("", LATEX, {}, "file"),
        ("tesis.pdf", b"MZ no es un PDF", {}, "file"),
        ("tesis.docx", make_zip({"a.txt": "x"}), {}, "file"),
        ("tesis.zip", make_zip({"../a.tex": "x"}), {}, "file"),
        ("tesis.pdf", EMPTY_PDF, {"references": ("r.bib", BIB)}, "references"),
        ("tesis.tex", LATEX, {"references": ("r.txt", BIB)}, "references"),
        ("tesis.tex", LATEX, {"references": ("r.bib", b"\0")}, "references"),
        ("tesis.tex", LATEX, {"data": {"analysis_level": "x"}}, "analysis_level"),
        ("tesis.tex", LATEX, {"data": {"owner_id": "x"}}, "body"),
        ("tesis.tex", LATEX, {"data": {"references": "x"}}, "references"),
        ("tesis.tex", LATEX, {"data": {"file": "x"}}, "file"),
        ("x" * 300 + ".tex", LATEX, {"references": ("r.bib", BIB)}, "file_name"),
    ],
)
def test_rejected_uploads_leave_nothing(
    workspace: Workspace,
    name: str,
    content: bytes | str,
    options: Mapping[str, Any],
    name_of_field: str,
) -> None:
    response = workspace.upload(name, content, **options)

    assert response.status_code == 422, response.text
    assert response.json()["fields"][0]["field"] == name_of_field
    assert workspace.get(f"/projects/{workspace.project_id}/documents") == []
    assert workspace.count_files() == 0


def test_an_upload_must_be_a_form_with_a_file(workspace: Workspace) -> None:
    path = f"/projects/{workspace.project_id}/documents"
    boundary = {"content-type": "multipart/form-data; boundary=x"}

    as_json = workspace.browser.post(path, {"file": "x"})
    without_file = workspace.browser.client.post(
        path, content=b"--x--\r\n", headers={**workspace.browser.csrf(), **boundary}
    )
    damaged = workspace.browser.client.post(
        path, content=b"--y", headers={**workspace.browser.csrf(), **boundary}
    )

    assert as_json.status_code == without_file.status_code == 422
    assert damaged.status_code in {400, 422}


def test_a_large_body_is_cut(workspace: Workspace) -> None:
    sent = 0

    def endless() -> Iterator[bytes]:
        nonlocal sent
        yield b'--x\r\ncontent-disposition: form-data; name="file"; filename="a.pdf"\r\n\r\n%PDF-'
        while sent < MAX_UPLOAD_BYTES * 2:
            sent += MEBIBYTE
            yield b"a" * MEBIBYTE

    headers = {**workspace.browser.csrf(), "content-type": "multipart/form-data; boundary=x"}
    upload_response = workspace.browser.client.post(
        f"/projects/{workspace.project_id}/documents", content=endless(), headers=headers
    )
    json_response = workspace.browser.post("/projects", {"name": "x" * MAX_BODY_BYTES})
    declared = workspace.upload("tesis.pdf", b"%PDF-" + b"a" * MAX_UPLOAD_BYTES)

    assert DEFAULT_LIMITS.max_bytes < MAX_UPLOAD_BYTES
    assert upload_response.json()["message"] == "La petición supera el tamaño permitido"
    for response in (upload_response, json_response, declared):
        assert response.status_code == 413
        assert response.headers["x-content-type-options"] == "nosniff"
    assert workspace.count_files() == 0


def test_nothing_is_received_without_a_session_and_the_token(
    workspace: Workspace, app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    received: list[str] = []
    original = Request.form

    def form(request: Any, **options: Any) -> Any:  # noqa: ANN401
        received.append(request.url.path)
        return original(request, **options)

    monkeypatch.setattr(Request, "form", form)
    path = f"/projects/{workspace.project_id}/documents"
    files = {"file": ("t.tex", LATEX)}
    with open_browser(app) as anonymous:
        without_session = anonymous.client.post(path, files=files, headers=anonymous.csrf())
    without_token = workspace.browser.client.post(
        path, files=files, headers={CSRF_HEADER: "inventado"}
    )

    assert (without_session.status_code, without_token.status_code) == (401, 403)
    assert received == []
    assert workspace.upload("t.tex", LATEX).status_code == 201
    assert received == [path]


def test_a_failed_transaction_leaves_no_files(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(*_arguments: object) -> None:
        raise OSError

    monkeypatch.setattr("rigor.application.documents.enqueue_job", fail)

    response = workspace.upload("t.tex", LATEX, references=("r.bib", BIB))

    assert response.status_code == 500
    assert workspace.count_files() == 0


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ExtractionFailure.NO_TEXT, "escaneado"),
        (ExtractionFailure.UNREADABLE, "dañado"),
        (ExtractionFailure.TOO_COMPLEX, "complejo"),
    ],
)
def test_a_document_that_cannot_be_read_fails_once(
    workspace: Workspace, failure: ExtractionFailure, message: str
) -> None:
    extractor = FakeExtractor([ExtractionError(failure)])
    workspace.use_pdf(extractor)

    document = workspace.extract("a.pdf", EMPTY_PDF)

    state = workspace.get(f"{document}/extraction")
    assert (state["document_status"], state["job"]["status"]) == ("failed", "failed")
    assert state["job"]["error"]["code"] == failure.value
    assert message in state["job"]["error"]["message"]
    assert (extractor.reads, state["totals"]) == (1, None)
    assert workspace.files() == {".pdf"}


def test_a_busy_service_is_tried_again(workspace: Workspace) -> None:
    extractor = FakeExtractor([ExtractionError(ExtractionFailure.SERVICE_BUSY)] * 2)
    workspace.use_pdf(extractor)

    document = workspace.extract("a.pdf", EMPTY_PDF)

    state = workspace.get(f"{document}/extraction")
    assert (state["document_status"], state["job"]["error"]) == ("extracted", None)
    assert extractor.reads == 3


def test_a_service_that_does_not_answer(workspace: Workspace) -> None:
    workspace.use_pdf(FakeExtractor([ExtractionError(ExtractionFailure.SERVICE_TIMEOUT)] * 9))
    document = workspace.extract("a.pdf", EMPTY_PDF)
    failed = workspace.get(f"{document}/extraction")

    workspace.use_pdf(FakeExtractor())
    workspace.repeat(document)
    recovered = workspace.get(f"{document}/extraction")
    workspace.use_pdf(FakeExtractor([ExtractionError(ExtractionFailure.UNREADABLE)]))
    workspace.repeat(document)
    again = workspace.get(f"{document}/extraction")

    assert (failed["document_status"], failed["job"]["error"]["code"]) == (
        "failed",
        "service_timeout",
    )
    assert (recovered["document_status"], recovered["job"]["status"]) == ("extracted", "completed")
    # Un fallo al repetir no pierde lo que ya se había extraído.
    assert (again["document_status"], again["job"]["status"]) == ("extracted", "failed")
    assert again["totals"] == recovered["totals"]


def test_an_unexpected_error_does_not_reveal_the_document(
    workspace: Workspace, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_logging("DEBUG")
    fragment = "fragmento privado del documento"
    workspace.use_pdf(FakeExtractor([RuntimeError(fragment)] * 9))

    failed = workspace.extract("a.pdf", EMPTY_PDF)
    workspace.use_pdf(FakeExtractor(text=f"{fragment} (Moreno, 2021)."))
    extracted = workspace.extract("b.pdf", EMPTY_PDF)

    state = workspace.browser.get(f"{failed}/extraction")
    assert state.json()["job"]["error"]["code"] == "RuntimeError"
    assert fragment not in state.text
    assert workspace.totals(extracted)["citations"] == 1
    captured = capsys.readouterr()
    assert "Paso terminado" in captured.out
    assert fragment not in captured.out + captured.err
    assert "Moreno" not in captured.out + captured.err
    with workspace.container.engine.connect() as connection:
        rows = connection.execute(text("SELECT analysis_job::text FROM analysis_job")).scalars()
        jobs = " ".join(rows)
    assert fragment not in jobs
    assert "Moreno" not in jobs


@pytest.mark.parametrize(
    ("limit", "value"), [("MAX_CITATIONS", 2), ("MAX_REFERENCES", 2), ("MAX_PARAGRAPH_LENGTH", 50)]
)
def test_a_document_beyond_the_limits(
    workspace: Workspace, monkeypatch: pytest.MonkeyPatch, limit: str, value: int
) -> None:
    monkeypatch.setattr(extraction_pipeline, limit, value)

    document = workspace.extract_latex()

    assert workspace.get(f"{document}/extraction")["job"]["error"]["code"] == "too_complex"


def set_status(container: Container, status: DocumentStatus) -> None:
    with container.engine.begin() as connection:
        connection.execute(text("UPDATE document_version SET status = :status"), {"status": status})


def test_each_action_needs_its_state(workspace: Workspace) -> None:
    pending = f"/documents/{workspace.upload('t.tex', LATEX).json()['id']}"

    def refused(document: str) -> list[int]:
        return [
            workspace.browser.post(f"{document}/{action}", data).status_code
            for action, data in (
                ("extraction", None),
                ("confirmation", None),
                ("references", NEW_REFERENCE),
            )
        ]

    # En cola todavía: ni repetir, ni confirmar, ni corregir.
    assert refused(pending) == [409, 409, 409]
    workspace.work()
    set_status(workspace.container, DocumentStatus.ANALYZING)
    assert refused(pending) == [409, 409, 409]


def test_a_project_deleted_during_the_extraction_stops_the_job(workspace: Workspace) -> None:
    created = workspace.upload("a.pdf", EMPTY_PDF).json()
    container = workspace.container

    class DeletingExtractor(FakeExtractor):
        def read(self, document: SourceDocument) -> RawDocument:
            with container.open_unit_of_work() as work:
                work.projects.delete(created["project_id"])
                work.commit()
            return super().read(document)

    workspace.use_pdf(DeletingExtractor())
    workspace.work()

    assert workspace.browser.get(f"/documents/{created['id']}").status_code == 404
    # El texto extraído no queda huérfano en el disco.
    assert workspace.files() == {".pdf"}
