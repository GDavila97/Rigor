"""Comprueba un archivo subido antes de guardarlo. No confía en su nombre ni en su extensión."""

import os
import stat
import zipfile
import zlib
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import BinaryIO

from rigor.domain.errors import InvalidValueError
from rigor.domain.validation import require
from rigor.ports.file_storage import FileExtension

MEBIBYTE = 1024 * 1024
CHUNK_SIZE = 64 * 1024
FIELD = "file"
PDF_SIGNATURE = b"%PDF-"
ZIP_SIGNATURE = b"PK\x03\x04"
BINARY_SIGNATURES = (PDF_SIGNATURE, b"PK", b"\x7fELF", b"MZ", b"\x89PNG", b"\xff\xd8\xff", b"GIF8")
TEXT_EXTENSIONS = {FileExtension.TEX, FileExtension.BIB}
DOCX_ENTRIES = {"[Content_Types].xml", "word/document.xml"}

END_RECORD_SIGNATURE = b"PK\x05\x06"
END_RECORD_SIZE = 22
MAX_COMMENT_SIZE = 65_535
MAX_ENTRY_RECORD_SIZE = 1024


@dataclass(frozen=True, slots=True, kw_only=True)
class UploadLimits:
    max_bytes: int = 50 * MEBIBYTE
    max_text_bytes: int = 10 * MEBIBYTE
    max_entries: int = 2_000
    max_expanded_bytes: int = 300 * MEBIBYTE
    max_ratio: int = 100
    # Un archivo pequeño puede comprimirse mucho sin ser peligroso.
    always_allowed_bytes: int = 10 * MEBIBYTE


DEFAULT_LIMITS = UploadLimits()


def validate_upload(
    content: BinaryIO,
    expected: FileExtension,
    limits: UploadLimits = DEFAULT_LIMITS,
) -> None:
    """`content` debe permitir volver al inicio, donde queda al terminar."""
    size = content.seek(0, os.SEEK_END)
    content.seek(0)
    require(size > 0, FIELD, "está vacío")
    is_text = expected in TEXT_EXTENSIONS
    require(
        size <= (limits.max_text_bytes if is_text else limits.max_bytes),
        FIELD,
        "supera el tamaño permitido",
    )
    match expected:
        case FileExtension.PDF:
            require(content.read(len(PDF_SIGNATURE)) == PDF_SIGNATURE, FIELD, "no es un PDF")
        case FileExtension.TEX | FileExtension.BIB:
            _require_text(content)
        case _:
            _require_safe_zip(content, size, expected, limits)
    content.seek(0)


def _require_text(content: BinaryIO) -> None:
    start = content.read(CHUNK_SIZE)
    require(not start.startswith(BINARY_SIGNATURES), FIELD, "no es un archivo de texto")
    chunk = start
    while chunk:
        require(b"\0" not in chunk, FIELD, "no es un archivo de texto")
        chunk = content.read(CHUNK_SIZE)


def _require_safe_zip(
    content: BinaryIO, size: int, expected: FileExtension, limits: UploadLimits
) -> None:
    kind = "DOCX" if expected is FileExtension.DOCX else "ZIP"
    require(content.read(len(ZIP_SIGNATURE)) == ZIP_SIGNATURE, FIELD, f"no es un {kind}")
    _require_small_directory(content, size, limits)
    try:
        with zipfile.ZipFile(content) as archive:
            entries = archive.infolist()
            require(len(entries) <= limits.max_entries, FIELD, "contiene demasiados archivos")
            names = {entry.filename for entry in entries}
            require(len(names) == len(entries), FIELD, "contiene nombres repetidos")
            for entry in entries:
                _require_safe_entry(entry)
            if expected is FileExtension.DOCX:
                require(names >= DOCX_ENTRIES, FIELD, "no es un DOCX")
            _require_bounded_expansion(archive, entries, size, limits)
    except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError, ValueError):
        raise InvalidValueError(FIELD, "está dañado o usa un formato no admitido") from None


def _require_small_directory(content: BinaryIO, size: int, limits: UploadLimits) -> None:
    """Lee el índice sin cargarlo: `ZipFile` reserva memoria por cada entrada declarada."""
    content.seek(max(0, size - END_RECORD_SIZE - MAX_COMMENT_SIZE))
    tail = content.read()
    position = tail.rfind(END_RECORD_SIGNATURE)
    record = tail[position : position + END_RECORD_SIZE]
    require(position >= 0 and len(record) == END_RECORD_SIZE, FIELD, "está dañado")
    entries = int.from_bytes(record[10:12], "little")
    directory_size = int.from_bytes(record[12:16], "little")
    require(
        entries <= limits.max_entries
        and directory_size <= limits.max_entries * MAX_ENTRY_RECORD_SIZE,
        FIELD,
        "contiene demasiados archivos",
    )
    content.seek(0)


def _require_safe_entry(entry: zipfile.ZipInfo) -> None:
    # `orig_filename` conserva lo que `ZipInfo` corrige, como un byte nulo.
    name = entry.orig_filename
    path = PurePosixPath(name)
    safe = (
        not path.is_absolute()
        and ".." not in path.parts
        and not any(character in name for character in ("\\", "\0", ":"))
        and not stat.S_ISLNK(entry.external_attr >> 16)
    )
    require(safe, FIELD, "contiene rutas no permitidas")
    require(not entry.flag_bits & 0x1, FIELD, "está protegido con contraseña")


def _require_bounded_expansion(
    archive: zipfile.ZipFile, entries: list[zipfile.ZipInfo], size: int, limits: UploadLimits
) -> None:
    allowed = min(
        limits.max_expanded_bytes, max(size * limits.max_ratio, limits.always_allowed_bytes)
    )
    require(
        sum(entry.file_size for entry in entries) <= allowed,
        FIELD,
        "ocupa demasiado al descomprimirse",
    )
    # El tamaño declarado puede ser falso: solo cuenta lo que se descomprime de verdad.
    expanded = 0
    for entry in entries:
        with archive.open(entry) as file:
            while chunk := file.read(CHUNK_SIZE):
                expanded += len(chunk)
                require(expanded <= allowed, FIELD, "ocupa demasiado al descomprimirse")
