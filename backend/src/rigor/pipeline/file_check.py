"""Tarea de ejemplo: comprueba en tres pasos que el documento guardado no ha cambiado."""

import hashlib
from collections.abc import Sequence

from rigor.domain.errors import NotFoundError
from rigor.domain.validation import JsonObject
from rigor.domain.values import StoragePath
from rigor.pipeline.runner import Step, StepContext
from rigor.ports.file_storage import FileStorage
from rigor.ports.unit_of_work import UnitOfWorkFactory

FILE_CHECK_TASK = "file_check"


def build_file_check_steps(
    open_unit_of_work: UnitOfWorkFactory, storage: FileStorage
) -> Sequence[Step]:
    def read_record(context: StepContext) -> JsonObject:
        with open_unit_of_work() as work:
            version = work.document_versions.get(context.job.document_version_id)
        if version is None:
            raise NotFoundError("No existe la versión del documento")
        return {"path": version.file_path.value, "sha256": version.sha256.value}

    def hash_file(context: StepContext) -> JsonObject:
        path = StoragePath(str(context.results["read_record"]["path"]))
        with storage.open(path) as file:
            return {"sha256": hashlib.file_digest(file, "sha256").hexdigest()}

    def compare(context: StepContext) -> JsonObject:
        recorded = context.results["read_record"]["sha256"]
        return {"unchanged": context.results["hash_file"]["sha256"] == recorded}

    return (
        Step("read_record", read_record),
        Step("hash_file", hash_file),
        Step("compare", compare),
    )
