from dataclasses import replace
from datetime import timedelta
from uuid import uuid4

import pytest

from rigor.domain.accounts import Invitation, InvitationStatus, PasswordReset, UserRole
from rigor.domain.errors import ConflictError
from rigor.domain.throttling import FORGET_AFTER, LoginThrottle
from rigor.domain.tokens import hash_setup_code, hash_token, new_setup_code, new_token
from support.factories import NOW, make_invitation, make_session, make_user

HOUR = timedelta(hours=1)
WEEK = timedelta(days=7)


@pytest.fixture
def invitation() -> Invitation:
    return make_invitation(uuid4())


def test_tokens_are_long_and_never_repeat() -> None:
    tokens = {new_token() for _ in range(100)}

    assert len(tokens) == 100
    assert all(len(token) >= 43 for token in tokens)
    assert len(hash_token("a")) == 64


def test_the_setup_code_can_be_typed_loosely() -> None:
    code = new_setup_code()

    assert len(code.replace("-", "")) == 20
    assert hash_setup_code(f" {code.lower().replace('-', ' ')} ") == hash_setup_code(code)
    assert hash_setup_code(new_setup_code()) != hash_setup_code(code)


def attempts(count: int) -> LoginThrottle:
    throttle = LoginThrottle(key_hash="clave", last_attempt_at=NOW)
    for _ in range(count):
        throttle = throttle.count_attempt(NOW)
    return throttle


@pytest.mark.parametrize(
    ("failed", "minutes"), [(5, 1), (6, 2), (7, 4), (8, 8), (9, 15), (10, 15), (5000, 15)]
)
def test_the_lock_grows_up_to_a_limit(failed: int, minutes: int) -> None:
    assert attempts(failed).locked_until == NOW + timedelta(minutes=minutes)


def test_the_first_attempts_do_not_lock() -> None:
    assert not attempts(4).is_locked(NOW)


def test_the_lock_expires() -> None:
    throttle = attempts(5)

    assert throttle.is_locked(NOW + timedelta(seconds=59))
    assert not throttle.is_locked(NOW + timedelta(seconds=60))


def test_old_attempts_are_forgotten() -> None:
    assert attempts(9).count_attempt(NOW + FORGET_AFTER).failed_attempts == 1


def test_an_invitation_goes_through_its_states(invitation: Invitation) -> None:
    assert invitation.status(NOW) is InvitationStatus.PENDING
    assert invitation.status(NOW + WEEK) is InvitationStatus.EXPIRED
    assert invitation.use(NOW).status(NOW) is InvitationStatus.USED
    assert invitation.revoke(NOW).status(NOW) is InvitationStatus.REVOKED


def test_only_a_pending_invitation_can_be_used(invitation: Invitation) -> None:
    for unusable in (invitation.use(NOW), invitation.revoke(NOW)):
        with pytest.raises(ConflictError):
            unusable.use(NOW)
    with pytest.raises(ConflictError):
        invitation.use(NOW + WEEK)


def test_a_used_invitation_does_not_change(invitation: Invitation) -> None:
    used = invitation.use(NOW)

    with pytest.raises(ConflictError):
        used.revoke(NOW)
    with pytest.raises(ConflictError):
        used.regenerate("otro", NOW + WEEK)


def test_regenerating_revives_a_revoked_invitation(invitation: Invitation) -> None:
    regenerated = invitation.revoke(NOW).regenerate("otro", NOW + 2 * WEEK)

    assert regenerated.status(NOW + WEEK) is InvitationStatus.PENDING
    assert regenerated.token_hash == "otro"


def test_a_session_expires_by_inactivity_and_by_age() -> None:
    session = make_session(uuid4())

    assert session.is_valid(NOW + timedelta(minutes=59), HOUR)
    assert not session.is_valid(NOW + HOUR, HOUR)

    active = replace(session, last_seen_at=session.expires_at)
    assert not active.is_valid(session.expires_at, HOUR)


def test_the_activity_of_a_session_is_not_saved_on_every_request() -> None:
    session = make_session(uuid4())

    assert not session.needs_touch(NOW + timedelta(seconds=59))
    assert session.needs_touch(NOW + timedelta(minutes=1))


def test_a_reset_link_expires() -> None:
    reset = PasswordReset(user_id=uuid4(), token_hash="hash", expires_at=NOW + HOUR)

    assert reset.is_valid(NOW)
    assert not reset.is_valid(NOW + HOUR)


def test_a_disabled_administrator_does_not_count() -> None:
    administrator = make_user()

    assert administrator.is_active_admin
    assert not replace(administrator, disabled_at=NOW).is_active_admin
    assert not make_user(role=UserRole.MEMBER).is_active_admin
