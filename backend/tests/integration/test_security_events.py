import json

import pytest

from rigor.api.main import create_app
from rigor.config import Settings
from rigor.domain.accounts import UserAccount
from support.api import OTHER_PASSWORD, PASSWORD, open_browser

pytestmark = pytest.mark.integration

WRONG = "contraseña que no es"
GUEST = "invitada@example.org"


def test_the_records_tell_what_happened_without_secrets(
    settings: Settings,
    admin: UserAccount,
    member: UserAccount,
    capsys: pytest.CaptureFixture[str],
) -> None:
    secrets = [PASSWORD, OTHER_PASSWORD, WRONG, GUEST, "example.org"]
    app = create_app(settings)
    with open_browser(app) as manager, open_browser(app, "198.51.100.9") as guest:
        guest.log_in("nadie@example.org", WRONG)
        for _ in range(5):
            guest.log_in(member.email.value, WRONG)
        manager.log_in(admin.email.value)
        secrets.append(manager.session_token or "")
        issued = manager.post("/admin/invitations", {"email": GUEST}).json()
        invitation_token = issued["link"]["url"].partition("#token=")[2]
        guest.post(
            "/auth/invitations/accept",
            {"token": invitation_token, "name": "Invitada", "password": PASSWORD},
        )
        guest.post("/auth/password", {"current_password": PASSWORD, "password": OTHER_PASSWORD})
        link = manager.post(f"/admin/users/{member.id}/password-reset").json()["url"]
        manager.send("PUT", f"/admin/users/{member.id}/role", {"role": "admin"})
        manager.post(f"/admin/users/{member.id}/disable")
        manager.post(f"/admin/users/{member.id}/enable")
        manager.post("/auth/logout")
        secrets += [invitation_token, link.partition("#token=")[2], guest.session_token or ""]

    output = capsys.readouterr().out
    events = [record for line in output.splitlines() if "type" in (record := json.loads(line))]
    assert [event["type"] for event in events] == [
        "login_failed",
        *["login_failed"] * 5,
        "account_locked",
        "login_succeeded",
        "invitation_created",
        "invitation_used",
        "password_changed",
        "password_reset_created",
        "role_changed",
        "user_disabled",
        "user_enabled",
        "logged_out",
    ]
    assert events[0]["user_id"] is None
    assert events[1]["user_id"] == str(member.id)
    assert events[-2]["actor_id"] == str(admin.id)
    assert all("timestamp" in event for event in events)
    assert all(secret and secret not in output for secret in secrets)
