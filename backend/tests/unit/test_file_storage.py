import hashlib
import stat
from io import BytesIO
from pathlib import Path
from typing import cast
from uuid import UUID, uuid4

import pytest

from rigor.adapters.disk.file_storage import DiskFileStorage
from rigor.domain.values import StoragePath
from rigor.ports.file_storage import FileExtension, UnsafePathError

CONTENT = b"contenido del documento"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    directory = tmp_path / "datos"
    directory.mkdir()
    return directory


@pytest.fixture
def storage(root: Path) -> DiskFileStorage:
    return DiskFileStorage(root)


def test_saves_a_project_file_under_a_generated_name(storage: DiskFileStorage, root: Path) -> None:
    project_id = uuid4()

    stored = storage.save_project_file(project_id, BytesIO(CONTENT), FileExtension.PDF)

    folder, owner, name = stored.path.value.split("/")
    assert (folder, owner) == ("projects", str(project_id))
    assert UUID(Path(name).stem).version == 4
    assert stored.sha256.value == hashlib.sha256(CONTENT).hexdigest()
    with storage.open(stored.path) as file:
        assert file.read() == CONTENT
    assert stat.S_IMODE((root / folder / owner).stat().st_mode) == 0o700


def test_deleting_a_project_only_removes_its_folder(storage: DiskFileStorage, root: Path) -> None:
    deleted, kept = uuid4(), uuid4()
    for project_id in (deleted, kept):
        storage.save_project_file(project_id, BytesIO(CONTENT), FileExtension.PDF)

    storage.delete_project(deleted)
    storage.delete_project(deleted)

    assert [path.name for path in (root / "projects").iterdir()] == [str(kept)]


def test_deletes_a_shared_file(storage: DiskFileStorage, root: Path) -> None:
    stored = storage.save_shared_file(BytesIO(CONTENT), FileExtension.PDF)

    storage.delete_file(stored.path)
    storage.delete_file(stored.path)

    assert list((root / "shared").iterdir()) == []


def test_an_interrupted_write_leaves_no_file(storage: DiskFileStorage, root: Path) -> None:
    class BrokenContent(BytesIO):
        def read(self, _size: int | None = -1, /) -> bytes:
            raise OSError

    with pytest.raises(OSError):  # noqa: PT011
        storage.save_shared_file(BrokenContent(), FileExtension.PDF)

    assert list((root / "shared").iterdir()) == []


def test_job_directory_is_removed_on_success(storage: DiskFileStorage, root: Path) -> None:
    job_id = uuid4()

    with storage.job_directory(job_id) as directory:
        (directory / "parcial.txt").write_text("datos")
        assert directory == root / "tmp" / str(job_id)

    assert list((root / "tmp").iterdir()) == []


def test_job_directory_is_removed_on_error(storage: DiskFileStorage, root: Path) -> None:
    def fail_halfway() -> None:
        with storage.job_directory(uuid4()) as directory:
            (directory / "parcial.txt").write_text("datos")
            raise ValueError

    with pytest.raises(ValueError):  # noqa: PT011
        fail_halfway()

    assert list((root / "tmp").iterdir()) == []


def test_job_directory_discards_leftovers_from_a_crash(
    storage: DiskFileStorage, root: Path
) -> None:
    job_id = uuid4()
    leftovers = root / "tmp" / str(job_id)
    leftovers.mkdir(parents=True)
    (leftovers / "viejo.txt").write_text("datos")

    with storage.job_directory(job_id) as directory:
        assert list(directory.iterdir()) == []


@pytest.mark.parametrize("project_id", ["..", ".", "../../fuera", "/fuera", "a/b", ""])
def test_rejects_an_identifier_that_escapes_its_folder(
    storage: DiskFileStorage, root: Path, project_id: str
) -> None:
    outside = root.parent / "fuera"
    outside.mkdir()
    forged = cast("UUID", project_id)

    with pytest.raises(UnsafePathError):
        storage.delete_project(forged)
    with pytest.raises(UnsafePathError):
        storage.save_project_file(forged, BytesIO(CONTENT), FileExtension.PDF)
    with pytest.raises(UnsafePathError), storage.job_directory(forged):
        pass

    assert outside.exists()
    assert root.exists()


def test_rejects_a_symbolic_link_that_leaves_the_data_directory(
    storage: DiskFileStorage, root: Path
) -> None:
    secret = root.parent / "secreto.txt"
    secret.write_text("secreto")
    (root / "enlace").symlink_to(secret)
    path = StoragePath("enlace")

    with pytest.raises(UnsafePathError):
        storage.open(path)
    with pytest.raises(UnsafePathError):
        storage.delete_file(path)

    assert secret.exists()
