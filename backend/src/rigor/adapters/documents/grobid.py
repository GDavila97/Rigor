import threading
import time
from collections.abc import Callable
from http import HTTPStatus
from typing import BinaryIO, Protocol

import httpx2

from rigor.adapters.documents.tei import read_tei
from rigor.domain.extraction.model import RawDocument
from rigor.ports.extractor import ExtractionError, ExtractionFailure, SourceDocument

FULLTEXT_PATH = "/api/processFulltextDocument"
CONNECT_SECONDS = 10
MAX_SIMULTANEOUS_REQUESTS = 2
# GROBID responde 503 cuando todos sus lugares están ocupados.
BUSY_WAITS_SECONDS = (5, 10, 20, 40)
MAX_RESPONSE_BYTES = 40 * 1024 * 1024
OPTIONS = {
    # Con consolidación, GROBID enviaría títulos y autores del documento a servicios externos.
    "consolidateHeader": "0",
    "consolidateCitations": "0",
    "includeRawCitations": "1",
    "teiCoordinates": ["ref", "biblStruct", "p", "head", "note"],
}


class FulltextService(Protocol):
    def process(self, pdf: BinaryIO) -> bytes:
        """Devuelve el documento en TEI XML."""
        ...


class GrobidClient:
    def __init__(
        self,
        base_url: str,
        *,
        timeout_seconds: float,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = httpx2.Client(
            base_url=base_url,
            timeout=httpx2.Timeout(timeout_seconds, connect=CONNECT_SECONDS),
            transport=transport,
            # Un proxy del entorno recibiría el documento completo.
            trust_env=False,
        )
        self._slots = threading.BoundedSemaphore(MAX_SIMULTANEOUS_REQUESTS)
        self._sleep = sleep

    def process(self, pdf: BinaryIO) -> bytes:
        with self._slots:
            for wait in (*BUSY_WAITS_SECONDS, None):
                content = self._request(pdf)
                if content is not None:
                    return content
                if wait is not None:
                    self._sleep(wait)
        raise ExtractionError(ExtractionFailure.SERVICE_BUSY)

    def _request(self, pdf: BinaryIO) -> bytes | None:
        """`None` si GROBID está ocupado."""
        pdf.seek(0)
        try:
            with self._client.stream(
                "POST",
                FULLTEXT_PATH,
                data=OPTIONS,
                files={"input": ("document.pdf", pdf, "application/pdf")},
            ) as response:
                if response.status_code == HTTPStatus.SERVICE_UNAVAILABLE:
                    return None
                if response.status_code != HTTPStatus.OK:
                    # Ante un PDF que no puede leer, GROBID responde 204, 400 o 500.
                    raise ExtractionError(ExtractionFailure.UNREADABLE)
                return _read_limited(response)
        except httpx2.TimeoutException:
            raise ExtractionError(ExtractionFailure.SERVICE_TIMEOUT) from None
        except httpx2.RequestError:
            raise ExtractionError(ExtractionFailure.SERVICE_UNAVAILABLE) from None


class PdfExtractor:
    def __init__(self, service: FulltextService) -> None:
        self._service = service

    def read(self, document: SourceDocument) -> RawDocument:
        return read_tei(self._service.process(document.content))


def _read_limited(response: httpx2.Response) -> bytes:
    content = bytearray()
    for chunk in response.iter_bytes():
        content += chunk
        if len(content) > MAX_RESPONSE_BYTES:
            raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
    return bytes(content)
