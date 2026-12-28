import posixpath
import re
import zipfile
import zlib
from collections.abc import Iterator, Mapping, Sequence

from rigor.adapters.documents.bibtex import read_bbl, read_bib, read_bibitems
from rigor.adapters.documents.latex_source import MAX_SOURCE_LENGTH, SourceTree, strip_ignored
from rigor.adapters.documents.latex_text import LatexReader, custom_commands
from rigor.domain.extraction.model import DetectedReference, RawDocument, RawParagraph
from rigor.domain.projects import DocumentFormat, ExtractionWarning
from rigor.ports.extractor import ExtractionError, ExtractionFailure, SourceDocument
from rigor.ports.file_storage import FileExtension

MAIN = "main.tex"
MAX_KEY_LENGTH = 200
READABLE = (".tex", ".bib", ".bbl")
DOCUMENT = re.compile(r"\\begin\{document\}(.*?)(?:\\end\{document\}|\Z)", re.DOTALL)
BIBLIOGRAPHY_FILES = re.compile(
    r"\\(?:bibliography|addbibresource)\s*(?:\[[^\]]*\])?\s*\{([^{}]*)\}"
)
BIBLIOGRAPHY_LIST = re.compile(
    r"\\begin\{thebibliography\}(.*?)(?:\\end\{thebibliography\}|\Z)", re.DOTALL
)
UNCITED = re.compile(r"\\nocite\s*\{([^{}]*)\}")


class LatexExtractor:
    """Lee LaTeX como texto. No compila, no ejecuta órdenes y no abre archivos ajenos."""

    def read(self, document: SourceDocument) -> RawDocument:
        try:
            return _read_project(
                _load(document), [_decode(item) for item in document.bibliographies]
            )
        except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):
            raise ExtractionError(ExtractionFailure.UNREADABLE) from None
        except RecursionError:
            raise ExtractionError(ExtractionFailure.TOO_COMPLEX) from None


def _load(document: SourceDocument) -> dict[str, str]:
    if document.extension is FileExtension.TEX:
        return {MAIN: _decode(document.content.read())}
    files = {}
    total = 0
    with zipfile.ZipFile(document.content) as archive:
        for entry in archive.infolist():
            if not entry.filename.lower().endswith(READABLE) or entry.filename.startswith(
                "__MACOSX/"
            ):
                continue
            with archive.open(entry) as file:
                content = file.read(MAX_SOURCE_LENGTH + 1)
            total += len(content)
            if total > MAX_SOURCE_LENGTH:
                raise ExtractionError(ExtractionFailure.TOO_COMPLEX)
            files[posixpath.normpath(entry.filename)] = _decode(content)
    return files


def _decode(content: bytes) -> str:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("latin-1")
    return text.replace("\0", "").replace("\r\n", "\n").replace("\r", "\n")


def _read_project(files: Mapping[str, str], bibliographies: Sequence[str]) -> RawDocument:
    main = _find_main(files)
    tree = SourceTree(files, root=posixpath.dirname(main))
    source = tree.expand(main)
    document = DOCUMENT.search(source)
    body = document[1] if document else source
    listed = BIBLIOGRAPHY_LIST.search(body)
    reader = LatexReader(BIBLIOGRAPHY_LIST.sub("\n\n", body))
    paragraphs = reader.read()
    if not paragraphs:
        raise ExtractionError(ExtractionFailure.NO_TEXT)
    if reader.commands & custom_commands(source):
        tree.warnings.add(ExtractionWarning.CUSTOM_COMMANDS_IGNORED)
    references = _read_bib_files(tree, source, bibliographies)
    if references:
        references = _only_used(references, paragraphs, source)
    elif listed:
        references = read_bibitems(listed[1])
    else:
        references = _read_compiled_bibliography(files, main)
    return RawDocument(
        format=DocumentFormat.LATEX,
        paragraphs=tuple(paragraphs),
        references=tuple(_without_repeated_keys(references)),
        warnings=frozenset(tree.warnings),
    )


def _find_main(files: Mapping[str, str]) -> str:
    """El archivo con `\\begin{document}`; si hay varios, `main.tex` o el menos profundo."""
    candidates = [
        name
        for name, content in files.items()
        if name.lower().endswith(".tex") and DOCUMENT.search(strip_ignored(content))
    ]
    if not candidates and len(files) == 1 and MAIN in files:
        return MAIN
    if not candidates:
        raise ExtractionError(ExtractionFailure.UNREADABLE)
    return min(
        candidates, key=lambda name: (posixpath.basename(name) != MAIN, name.count("/"), name)
    )


def _read_bib_files(
    tree: SourceTree, source: str, uploaded: Sequence[str]
) -> list[DetectedReference]:
    references = [reference for content in uploaded for reference in read_bib(content)]
    if uploaded:
        return references
    for names in BIBLIOGRAPHY_FILES.findall(source):
        for name in names.split(","):
            if path := tree.find(name, ".bib"):
                references.extend(read_bib(tree.files[path]))
    return references


def _read_compiled_bibliography(files: Mapping[str, str], main: str) -> list[DetectedReference]:
    compiled = f"{main.removesuffix('.tex')}.bbl"
    names = [compiled] if compiled in files else [name for name in files if name.endswith(".bbl")]
    return read_bbl(strip_ignored(files[names[0]])) if len(names) == 1 else []


def _only_used(
    references: Sequence[DetectedReference], paragraphs: Sequence[RawParagraph], source: str
) -> list[DetectedReference]:
    """Un .bib suele ser una biblioteca entera: solo cuenta lo que el documento lista."""
    used = {key for item in paragraphs for hint in item.hints for key in hint.keys}
    used |= {key.strip() for keys in UNCITED.findall(source) for key in keys.split(",")}
    return [reference for reference in references if "*" in used or reference.key in used]


def _without_repeated_keys(
    references: Sequence[DetectedReference],
) -> Iterator[DetectedReference]:
    seen: set[str] = set()
    for reference in references:
        # Una clave más larga es una entrada mal cerrada, y no cabe en el índice de la base.
        if 0 < len(reference.key) <= MAX_KEY_LENGTH and reference.key not in seen:
            seen.add(reference.key)
            yield reference
