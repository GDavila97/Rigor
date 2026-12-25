from datetime import timedelta
from uuid import uuid4

import pytest

from rigor.domain.errors import InvalidTransitionError
from rigor.domain.jobs import AnalysisJob, JobStatus, JobType
from support.factories import NOW

LATER = NOW + timedelta(minutes=5)


@pytest.fixture
def job() -> AnalysisJob:
    return AnalysisJob(document_version_id=uuid4(), type=JobType.EXTRACTION)


def test_completes_after_saving_its_steps(job: AnalysisJob) -> None:
    running = job.start(NOW).save_step("read", {"pages": 3}, progress=50)
    completed = running.complete(LATER)

    assert running.status is JobStatus.RUNNING
    assert running.checkpoint.includes("read")
    assert completed.status is JobStatus.COMPLETED
    assert (completed.progress, completed.started_at, completed.finished_at) == (100, NOW, LATER)


def test_a_retry_keeps_the_checkpoint_and_the_first_start(job: AnalysisJob) -> None:
    failed = job.start(NOW).save_step("read", {}, progress=50).requeue("OSError")
    resumed = failed.start(LATER)

    assert failed.status is JobStatus.QUEUED
    assert failed.error == "OSError"
    assert resumed.started_at == NOW
    assert resumed.checkpoint.includes("read")
    assert resumed.complete(LATER).error is None


def test_a_running_job_can_start_again_after_a_crash(job: AnalysisJob) -> None:
    assert job.start(NOW).start(LATER).status is JobStatus.RUNNING


def test_failing_records_the_error(job: AnalysisJob) -> None:
    failed = job.start(NOW).fail("OSError", LATER)

    assert (failed.status, failed.error, failed.finished_at) == (JobStatus.FAILED, "OSError", LATER)


def test_a_finished_job_does_not_change(job: AnalysisJob) -> None:
    cancelled = job.cancel(NOW)

    assert cancelled.status is JobStatus.CANCELLED
    with pytest.raises(InvalidTransitionError, match="ya concluyó"):
        cancelled.start(LATER)
