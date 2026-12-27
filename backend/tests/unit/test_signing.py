import time

import pytest

from rigor.api.signing import Signer
from rigor.bootstrap import derive_key
from rigor.config import load_settings


def test_reads_what_it_signed() -> None:
    signer = Signer(b"clave")

    assert signer.load(signer.dump({"state": "ñ"}, 60)) == {"state": "ñ"}


@pytest.mark.parametrize("signed", ["", ".", "a.b", "ñ.ñ"])
def test_rejects_what_it_did_not_sign(signed: str) -> None:
    assert Signer(b"clave").load(signed) is None


def test_rejects_changes_and_other_keys() -> None:
    signed = Signer(b"clave").dump({"state": "a"}, 60)

    assert Signer(b"clave").load("A" + signed) is None
    assert Signer(b"otra").load(signed) is None


def test_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    signed = Signer(b"clave").dump({"state": "a"}, 60)
    later = time.time() + 61
    monkeypatch.setattr("rigor.api.signing.time.time", lambda: later)

    assert Signer(b"clave").load(signed) is None


@pytest.mark.usefixtures("valid_environment")
def test_each_purpose_has_its_own_key() -> None:
    settings = load_settings()

    assert derive_key(settings, "csrf") != derive_key(settings, "oauth")
