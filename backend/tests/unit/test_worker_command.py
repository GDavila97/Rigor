import runpy
import sys

import pytest

from rigor.config import ConfigurationError, Settings
from rigor.ports.job_queue import QueueName
from rigor.workers import __main__ as command


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[QueueName]:
    queues: list[QueueName] = []

    async def record(_settings: Settings, queue: QueueName) -> None:
        queues.append(queue)

    monkeypatch.setattr(command, "run_worker", record)
    return queues


@pytest.mark.usefixtures("valid_environment")
@pytest.mark.parametrize("queue", list(QueueName))
def test_starts_the_worker_of_the_given_queue(started: list[QueueName], queue: QueueName) -> None:
    command.main([queue.value])

    assert started == [queue]


@pytest.mark.usefixtures("valid_environment")
def test_rejects_an_unknown_queue(started: list[QueueName]) -> None:
    with pytest.raises(SystemExit):
        command.main(["otra"])

    assert started == []


def test_does_not_start_without_configuration(
    started: list[QueueName], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SECRET_KEY", raising=False)

    with pytest.raises(ConfigurationError):
        command.main(["cpu"])

    assert started == []


def test_the_gpu_worker_runs_one_job_at_a_time() -> None:
    assert command.CONCURRENCY[QueueName.GPU] == 1


def test_the_module_can_be_executed(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "argv", ["rigor.workers", "--help"])
    monkeypatch.delitem(sys.modules, "rigor.workers.__main__")

    with pytest.raises(SystemExit) as result:
        runpy.run_module("rigor.workers", run_name="__main__")

    assert result.value.code == 0
    assert "cola que atiende" in capsys.readouterr().out
