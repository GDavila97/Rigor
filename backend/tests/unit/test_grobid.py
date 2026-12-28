import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, HTTPServer
from io import BytesIO
from xml.sax.saxutils import escape

import httpx2
import pytest

from rigor.adapters.documents import grobid
from rigor.adapters.documents.grobid import BUSY_WAITS_SECONDS, GrobidClient, PdfExtractor
from rigor.domain.bibliography import ReferenceType
from rigor.domain.citations import CitationStyle
from rigor.domain.extraction.model import Extraction, ParagraphKind
from rigor.ports.extractor import ExtractionError, ExtractionFailure
from rigor.ports.file_storage import FileExtension
from support.documents import EMPTY_PDF, RecordedGrobid, extract, full_text, linked

URL = "http://127.0.0.1:8070"
TEI = '<TEI xmlns="http://www.tei-c.org/ns/1.0">{content}</TEI>'

type Handler = Callable[[httpx2.Request], httpx2.Response]


def make_client(handler: Handler, waits: list[float] | None = None) -> GrobidClient:
    record = (waits if waits is not None else []).append
    return GrobidClient(
        URL, timeout_seconds=30, transport=httpx2.MockTransport(handler), sleep=record
    )


def failure_of(handler: Handler, waits: list[float] | None = None) -> ExtractionError:
    with pytest.raises(ExtractionError) as error:
        make_client(handler, waits).process(BytesIO(EMPTY_PDF))
    return error.value


def test_grobid_must_not_consult_other_services() -> None:
    received = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        received.append((request.url.path, request.read().decode()))
        return httpx2.Response(200, content=b"<TEI/>")

    content = make_client(handle).process(BytesIO(EMPTY_PDF))

    [(path, body)] = received
    fields = {
        part.split('"')[1]: part.split("\r\n")[-2] for part in body.split("--")[1:] if '"' in part
    }
    assert content == b"<TEI/>"
    assert path == "/api/processFulltextDocument"
    assert (fields["consolidateHeader"], fields["consolidateCitations"]) == ("0", "0")
    # El nombre del archivo de la persona no sale de la aplicación.
    assert 'filename="document.pdf"' in body


def test_waits_and_repeats_when_grobid_is_busy() -> None:
    answers = [httpx2.Response(503), httpx2.Response(503), httpx2.Response(200, content=b"listo")]
    bodies: list[bytes] = []
    waits: list[float] = []

    def handle(request: httpx2.Request) -> httpx2.Response:
        bodies.append(request.read())
        return answers.pop(0)

    assert make_client(handle, waits).process(BytesIO(EMPTY_PDF)) == b"listo"
    assert waits == list(BUSY_WAITS_SECONDS[:2])
    assert all(EMPTY_PDF in body for body in bodies)


def test_gives_up_when_grobid_stays_busy() -> None:
    waits: list[float] = []

    error = failure_of(lambda _request: httpx2.Response(503), waits)

    assert (error.failure, error.is_permanent) == (ExtractionFailure.SERVICE_BUSY, False)
    assert waits == list(BUSY_WAITS_SECONDS)


@pytest.mark.parametrize(
    ("raised", "failure"),
    [
        (httpx2.ReadTimeout("texto del documento"), ExtractionFailure.SERVICE_TIMEOUT),
        (httpx2.ConnectError("texto del documento"), ExtractionFailure.SERVICE_UNAVAILABLE),
        (httpx2.DecodingError("texto del documento"), ExtractionFailure.SERVICE_UNAVAILABLE),
    ],
)
def test_connection_failures_can_be_retried(
    raised: httpx2.RequestError, failure: ExtractionFailure
) -> None:
    def handle(_request: httpx2.Request) -> httpx2.Response:
        raise raised

    error = failure_of(handle)

    assert (error.failure, error.is_permanent) == (failure, False)
    assert "documento" not in str(error)


@pytest.mark.parametrize("status", [204, 400, 500])
def test_a_pdf_that_grobid_cannot_read(status: int) -> None:
    error = failure_of(lambda _request: httpx2.Response(status, text="detalle"))

    assert (error.failure, error.is_permanent) == (ExtractionFailure.UNREADABLE, True)


def test_the_answer_has_a_maximum_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(grobid, "MAX_RESPONSE_BYTES", 10)

    error = failure_of(lambda _request: httpx2.Response(200, content=b"x" * 11))

    assert error.failure is ExtractionFailure.TOO_COMPLEX


def test_simultaneous_requests_are_limited() -> None:
    active, highest = 0, 0
    lock = threading.Lock()
    full, exceeded = threading.Event(), threading.Event()

    def handle(_request: httpx2.Request) -> httpx2.Response:
        nonlocal active, highest
        with lock:
            active += 1
            highest = max(highest, active)
            if active == grobid.MAX_SIMULTANEOUS_REQUESTS:
                full.set()
            if active > grobid.MAX_SIMULTANEOUS_REQUESTS:
                exceeded.set()
        # Nadie termina hasta que haya dos a la vez, y luego se da tiempo a que entre una de más.
        full.wait(5)
        exceeded.wait(0.1)
        with lock:
            active -= 1
        return httpx2.Response(200, content=b"listo")

    client = make_client(handle)
    threads = [
        threading.Thread(target=client.process, args=(BytesIO(EMPTY_PDF),)) for _ in range(6)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert highest == grobid.MAX_SIMULTANEOUS_REQUESTS


def test_the_document_does_not_go_through_a_proxy(monkeypatch: pytest.MonkeyPatch) -> None:
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"listo")

        def log_message(self, *_values: object) -> None:
            """Sin registros en la consola."""

    # Nadie escucha en el puerto 9: si se usara el proxy, la petición fallaría.
    for name in ("http_proxy", "all_proxy"):
        monkeypatch.setenv(name, "http://127.0.0.1:9")
    monkeypatch.delenv("no_proxy", raising=False)
    monkeypatch.delenv("NO_PROXY", raising=False)
    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        server.timeout = 5
        threading.Thread(target=server.handle_request, daemon=True).start()
        client = GrobidClient(f"http://127.0.0.1:{server.server_port}", timeout_seconds=30)

        assert client.process(BytesIO(EMPTY_PDF)) == b"listo"


def read(content: str) -> Extraction:
    service = RecordedGrobid(TEI.format(content=content).encode())
    return extract(PdfExtractor(service), EMPTY_PDF, FileExtension.PDF)


def body(*paragraphs: str, references: str = "") -> str:
    content = "".join(f'<p coords="2,10,20,30,40">{item}</p>' for item in paragraphs)
    return (
        f"<text><body><div><head>1. Inicio</head>{content}</div></body>"
        f"<back><div><listBibl>{references}</listBibl></div></back></text>"
    )


def entry(key: str, raw: str, content: str = "") -> str:
    return (
        f'<biblStruct xml:id="{key}" coords="3,1,1,1,1">{content}'
        f'<note type="raw_reference">{escape(raw)}</note></biblStruct>'
    )


MORENO = entry(
    "b0",
    "Moreno, A. (2021). Un estudio. Revista, 4, e10–e20.",
    "<analytic><title>Un estudio</title><author><persName><forename>A</forename>"
    "<surname>Moreno</surname></persName></author><idno type='DOI'>10.1000/ABC</idno></analytic>"
    "<monogr><title>Revista</title><imprint><biblScope unit='volume'>4</biblScope>"
    "<biblScope unit='page' from='10' to='20'/><date when='2021-03'/></imprint></monogr>"
    "<ptr target='https://example.org/a'/>",
)


def test_a_reference_with_its_data_and_page() -> None:
    extraction = read(
        body(
            'Se sabe <ref type="bibr" target="#b0" coords="2,1,1,1,1">(Moreno, 2021)</ref>.',
            references=MORENO,
        )
    )

    [reference], [citation] = extraction.references, extraction.citations
    assert (reference.key, reference.title, reference.venue) == (
        "moreno2021",
        "Un estudio",
        "Revista",
    )
    assert (reference.authors, reference.year) == (("Moreno, A.",), 2021)
    # GROBID quita la letra de las páginas electrónicas: manda el texto de la entrada.
    assert (reference.volume, reference.pages) == ("4", "e10-e20")
    assert (reference.doi, reference.type) == ("10.1000/abc", ReferenceType.ARTICLE)
    assert (linked(citation), citation.page) == (["moreno2021"], 2)
    assert extraction.paragraphs[-1].page == 3


def test_references_with_little_data() -> None:
    book = entry(
        "b1",
        "Texto que no sigue ningún formato conocido",
        "<monogr><title>Un libro</title><author><orgName>Instituto Ficticio</orgName></author>"
        "<author/><imprint><biblScope unit='page'>7</biblScope></imprint></monogr>",
    )
    named = entry(
        "b2",
        "Otro texto sin formato",
        "<analytic><title/><author><persName><surname>Soto</surname></persName></author></analytic>"
        "<monogr><title>Actas</title><imprint><biblScope unit='page' from='7'/>"
        "<date when='s. f.'/></imprint></monogr>",
    )
    empty = "<biblStruct/>"

    extraction = read(body("Texto.", references=book + named + empty))

    first, second, third = extraction.references
    assert (first.title, first.authors, first.pages) == ("Un libro", ("Instituto Ficticio",), "7")
    assert (second.title, second.authors, second.pages) == ("Actas", ("Soto",), "7")
    assert (second.venue, third.original_text) == (None, "—")


NUMBERED = "".join(
    entry(f"b{number}", f"{number + 1}. Autor{number} A. Un título. Revista. 2020;1:1-2.")
    for number in range(9)
)


def test_superscripts_that_grobid_flattens() -> None:
    extraction = read(
        body(
            'Es un hecho <ref type="bibr" target="#b0">1</ref>. Otro más en la memoria3–5.',
            "Se midió la temperatura 7 . Hubo 12 casos y 40 , además.",
            references=NUMBERED,
        )
    )

    assert [(item.marker, linked(item)) for item in extraction.citations] == [
        ("1", ["1"]),
        ("3–5", ["3", "4", "5"]),
        ("7", ["7"]),
    ]
    assert {item.style for item in extraction.citations} == {CitationStyle.SUPERSCRIPT}


def test_structure_of_the_document() -> None:
    header = (
        "<teiHeader><fileDesc><titleStmt><title>Un título</title></titleStmt></fileDesc>"
        "<profileDesc><abstract><p>El resumen.</p></abstract></profileDesc></teiHeader>"
    )
    content = (
        "<text><body><div><head/><p>Un<lb/>párrafo.<ref type='foot' target='#n1'>1</ref></p>"
        "<formula>E=mc</formula><list><item>Punto.</item></list>"
        "<figure><table><row><cell>Celda</cell></row></table><figDesc>Una figura.</figDesc>"
        "</figure></div>"
        "<note place='foot' xml:id='n1' coords='x,1'>Según Soto (2015).</note></body>"
        "<back><div type='annex'><div><p coords='0,1'>Anexo.</p></div></div></back></text>"
    )

    extraction = read(header + content)

    assert [(item.text, item.kind) for item in extraction.paragraphs] == [
        ("Un título", ParagraphKind.HEADING),
        ("El resumen.", ParagraphKind.BODY),
        ("Un párrafo.", ParagraphKind.BODY),
        ("Punto.", ParagraphKind.BODY),
        ("Celda", ParagraphKind.TABLE),
        ("Una figura.", ParagraphKind.BODY),
        ("Anexo.", ParagraphKind.BODY),
        ("Según Soto (2015).", ParagraphKind.FOOTNOTE),
    ]
    assert {item.page for item in extraction.paragraphs} == {None}
    assert extraction.citations[0].sentence == "Un párrafo."


@pytest.fixture(params=["en-numeric", "es-autor-anio", "es-varias-claves"])
def recorded(request: pytest.FixtureRequest) -> Extraction:
    service = RecordedGrobid.load(request.param)
    return extract(PdfExtractor(service), EMPTY_PDF, FileExtension.PDF)


def test_recorded_answers(recorded: Extraction) -> None:
    text = full_text(recorded)

    assert len(recorded.references) == 9
    assert len(recorded.citations) >= 9
    assert all(citation.page for citation in recorded.citations)
    for citation in recorded.citations:
        assert text[citation.span.start : citation.span.end] == citation.marker


@pytest.mark.parametrize(
    ("content", "failure"),
    [
        (
            b'<!DOCTYPE TEI [<!ENTITY x SYSTEM "file:///etc/hosts">]><TEI>&x;</TEI>',
            ExtractionFailure.UNREADABLE,
        ),
        (b"<html/>", ExtractionFailure.UNREADABLE),
        (b"no es XML", ExtractionFailure.UNREADABLE),
        (TEI.format(content="<text><body/></text>").encode(), ExtractionFailure.NO_TEXT),
        (
            TEI.format(content=body("<hi>" * 5_000 + "x" + "</hi>" * 5_000)).encode(),
            ExtractionFailure.TOO_COMPLEX,
        ),
    ],
)
def test_answers_that_are_not_a_document(content: bytes, failure: ExtractionFailure) -> None:
    with pytest.raises(ExtractionError) as error:
        extract(PdfExtractor(RecordedGrobid(content)), EMPTY_PDF, FileExtension.PDF)

    assert error.value.failure is failure
