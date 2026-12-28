import io
import stat
import struct
import zipfile
from collections.abc import Callable

import pytest

from rigor.application.uploads import UploadLimits, validate_upload
from rigor.domain.errors import InvalidValueError
from rigor.ports.file_storage import FileExtension

DOCX = {"[Content_Types].xml": b"<Types/>", "word/document.xml": b"<document/>"}
MEBIBYTE = 1024 * 1024


def make_zip(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def check(
    content: bytes, expected: FileExtension, limits: UploadLimits | None = None
) -> io.BytesIO:
    file = io.BytesIO(content)
    validate_upload(file, expected, limits or UploadLimits())
    return file


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        (b"%PDF-1.7\ncontenido", FileExtension.PDF),
        (make_zip(DOCX), FileExtension.DOCX),
        (make_zip({"main.tex": b"\\documentclass{article}", "img/": b""}), FileExtension.ZIP),
        ("\\section{Introducción}".encode(), FileExtension.TEX),
        ("\\section{Introducción}".encode("latin-1"), FileExtension.TEX),
        (b"a" * 200_000, FileExtension.TEX),
        (b"@article{a, title={Uno}}", FileExtension.BIB),
    ],
)
def test_accepts_valid_files_and_rewinds_them(content: bytes, expected: FileExtension) -> None:
    assert check(content, expected).read() == content


@pytest.mark.parametrize(
    ("content", "expected", "reason"),
    [
        (b"", FileExtension.PDF, "vacío"),
        (b"MZ ejecutable", FileExtension.PDF, "no es un PDF"),
        (make_zip(DOCX), FileExtension.PDF, "no es un PDF"),
        (b"%PDF-1.7", FileExtension.DOCX, "no es un DOCX"),
        (make_zip({"otro.txt": b"x"}), FileExtension.DOCX, "no es un DOCX"),
        (b"%PDF-1.7", FileExtension.ZIP, "no es un ZIP"),
        (b"%PDF-1.7", FileExtension.TEX, "no es un archivo de texto"),
        (b"texto\0binario", FileExtension.TEX, "no es un archivo de texto"),
        (b"a" * 100_000 + b"\0", FileExtension.TEX, "no es un archivo de texto"),
        (make_zip(DOCX), FileExtension.BIB, "no es un archivo de texto"),
        (b"PK\x03\x04 cortado", FileExtension.ZIP, "dañado"),
        (b"PK\x03\x04" + make_zip(DOCX)[:-30], FileExtension.ZIP, "dañado"),
    ],
)
def test_rejects_a_false_type(content: bytes, expected: FileExtension, reason: str) -> None:
    with pytest.raises(InvalidValueError, match=reason) as error:
        check(content, expected)

    assert error.value.field == "file"


@pytest.mark.parametrize(
    ("content", "expected"),
    [(b"%PDF-" + b"a" * 100, FileExtension.PDF), (b"a" * 60, FileExtension.TEX)],
)
def test_rejects_a_huge_file(content: bytes, expected: FileExtension) -> None:
    with pytest.raises(InvalidValueError, match="supera el tamaño"):
        check(content, expected, UploadLimits(max_bytes=100, max_text_bytes=50))


def test_rejects_a_zip_bomb() -> None:
    bomb = make_zip({"bomba.txt": b"0" * (40 * MEBIBYTE)})

    assert len(bomb) < 100_000
    with pytest.raises(InvalidValueError, match="ocupa demasiado"):
        check(bomb, FileExtension.ZIP)


def test_rejects_a_docx_that_expands_beyond_the_limit() -> None:
    limits = UploadLimits(max_expanded_bytes=1000)

    with pytest.raises(InvalidValueError, match="ocupa demasiado"):
        check(make_zip({**DOCX, "word/media/a.bin": b"0" * 2000}), FileExtension.DOCX, limits)


def with_declared_size(archive: bytes, real: int, declared: int) -> bytes:
    return archive.replace(struct.pack("<L", real), struct.pack("<L", declared))


def test_a_false_declared_size_does_not_hide_a_bomb() -> None:
    real = 40 * MEBIBYTE
    lying = with_declared_size(make_zip({"bomba.txt": b"0" * real}), real, 10)

    with pytest.raises(InvalidValueError, match="dañado"):
        check(lying, FileExtension.ZIP)


def test_counts_what_is_really_expanded(monkeypatch: pytest.MonkeyPatch) -> None:
    archive = make_zip({"a.txt": b"0" * 5000})
    read_info = zipfile.ZipFile.infolist

    def understate(self: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
        return [_Understated(entry) for entry in read_info(self)]

    monkeypatch.setattr(zipfile.ZipFile, "infolist", understate)
    limits = UploadLimits(max_expanded_bytes=1000)

    with pytest.raises(InvalidValueError, match="ocupa demasiado"):
        check(archive, FileExtension.ZIP, limits)


class _Understated(zipfile.ZipInfo):
    def __init__(self, entry: zipfile.ZipInfo) -> None:
        for name in zipfile.ZipInfo.__slots__:
            if name != "file_size" and hasattr(entry, name):
                setattr(self, name, getattr(entry, name))
        self._reads = 0
        self._real_size = entry.file_size

    @property
    def file_size(self) -> int:  # type: ignore[override]
        self._reads += 1
        return 0 if self._reads == 1 else self._real_size


def test_rejects_too_many_entries() -> None:
    archive = make_zip({f"{number}.txt": b"" for number in range(11)})

    with pytest.raises(InvalidValueError, match="demasiados archivos"):
        check(archive, FileExtension.ZIP, UploadLimits(max_entries=10))


def test_a_false_entry_count_does_not_hide_the_rest() -> None:
    archive = bytearray(make_zip({f"{number}.txt": b"" for number in range(11)}))
    archive[-14:-10] = struct.pack("<HH", 1, 1)

    with pytest.raises(InvalidValueError, match=r"demasiados archivos|dañado"):
        check(bytes(archive), FileExtension.ZIP, UploadLimits(max_entries=10))


def zip_with(change: Callable[[zipfile.ZipInfo], None]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        entry = zipfile.ZipInfo("archivo.txt")
        change(entry)
        archive.writestr(entry, b"contenido")
    return buffer.getvalue()


def as_symlink(entry: zipfile.ZipInfo) -> None:
    entry.create_system = 3
    entry.external_attr = (stat.S_IFLNK | 0o777) << 16


@pytest.mark.parametrize(
    "name", ["../fuera.txt", "a/../../fuera.txt", "/etc/passwd", "..\\fuera.txt", "C:/fuera.txt"]
)
def test_rejects_paths_that_escape(name: str) -> None:
    with pytest.raises(InvalidValueError, match="rutas no permitidas"):
        check(make_zip({name: b"x"}), FileExtension.ZIP)


def test_rejects_symbolic_links() -> None:
    with pytest.raises(InvalidValueError, match="rutas no permitidas"):
        check(zip_with(as_symlink), FileExtension.ZIP)


def test_rejects_names_with_a_null_byte() -> None:
    archive = make_zip({"a_b.txt": b"x"}).replace(b"a_b.txt", b"a\0b.txt")

    with pytest.raises(InvalidValueError, match="rutas no permitidas"):
        check(archive, FileExtension.ZIP)


def test_rejects_encrypted_files() -> None:
    archive = bytearray(make_zip({"a.txt": b"x"}))
    directory = archive.index(b"PK\x01\x02")
    archive[directory + 8] |= 0x1

    with pytest.raises(InvalidValueError, match="protegido con contraseña"):
        check(bytes(archive), FileExtension.ZIP)


@pytest.mark.filterwarnings("ignore:Duplicate name")
def test_rejects_repeated_names() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("a.txt", b"uno")
        archive.writestr("a.txt", b"dos")

    with pytest.raises(InvalidValueError, match="nombres repetidos"):
        check(buffer.getvalue(), FileExtension.ZIP)
