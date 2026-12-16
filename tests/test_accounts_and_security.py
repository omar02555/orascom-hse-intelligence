"""Phase A security, account-lifecycle, RBAC, and privacy tests."""

from __future__ import annotations

from io import BytesIO
import pytest
from PIL import Image

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client
from django.urls import reverse

from apps.accounts.models import CustomUser
from apps.audit.models import AuditLog
from apps.profiles.models import EngineerProfile, ManagerProfile


def _make_jpeg_bytes(color=(32, 77, 66)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", (120, 120), color=color).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.django_db
def test_bootstrap_hse_manager_creates_manager_and_audit(monkeypatch, strong_password):
    monkeypatch.setenv("HSE_MANAGER_INITIAL_PASSWORD", strong_password)
    call_command(
        "bootstrap_hse_manager",
        email="Manager.Lead@Orascom-HSE.local",
        full_name="Tariq El-Masry",
    )
    mgr = CustomUser.objects.get(email="manager.lead@orascom-hse.local")
    assert mgr.role == CustomUser.Role.HSE_MANAGER
    assert mgr.must_change_password is False
    assert ManagerProfile.objects.filter(user=mgr).exists()
    assert AuditLog.objects.filter(action="HSE_MANAGER_BOOTSTRAPPED", actor_email=mgr.email).exists()

    with pytest.raises(CommandError):
        call_command(
            "bootstrap_hse_manager",
            email="MANAGER.LEAD@orascom-hse.local",
            full_name="Duplicate",
        )


@pytest.mark.django_db
def test_public_signup_routes_rejected(client: Client):
    for path in ("/accounts/signup/", "/accounts/register/", "/signup/", "/register/"):
        resp_get = client.get(path)
        resp_post = client.post(path, {"email": "attacker@example.com", "password": "Password123456!"})
        assert resp_get.status_code == 403
        assert resp_post.status_code == 403


@pytest.mark.django_db
def test_manager_creates_engineer_and_rejects_duplicate_email(strong_password):
    manager = CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    client = Client()
    assert client.login(email="mgr@orascom.local", password=strong_password)

    resp = client.post(
        reverse("manager:engineer_create"),
        {
            "full_name": "Nadia Hassan",
            "email": "  Nadia.Hassan@Orascom.Local ",
            "initial_password": strong_password,
            "confirm_initial_password": strong_password,
        },
        follow=True,
    )
    assert resp.status_code == 200
    eng = CustomUser.objects.get(email="nadia.hassan@orascom.local")
    assert eng.role == CustomUser.Role.HSE_ENGINEER
    assert eng.must_change_password is True
    assert eng.password != strong_password
    assert EngineerProfile.objects.filter(user=eng).exists()
    # Never display initial password in detail page after creation
    assert strong_password.encode() not in resp.content

    # Duplicate email (case/whitespace variation) rejected
    dup_resp = client.post(
        reverse("manager:engineer_create"),
        {
            "full_name": "Nadia Duplicate",
            "email": "NADIA.HASSAN@orascom.local",
            "initial_password": strong_password,
            "confirm_initial_password": strong_password,
        },
    )
    assert dup_resp.status_code == 400
    assert CustomUser.objects.filter(email__iexact="nadia.hassan@orascom.local").count() == 1


@pytest.mark.django_db
def test_engineer_first_login_enforces_password_change(strong_password, alt_strong_password):
    manager = CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    eng = CustomUser.objects.create_user(
        email="eng1@orascom.local",
        full_name="Engineer One",
        password=strong_password,
        created_by=manager,
        must_change_password=True,
    )
    client = Client()
    login_resp = client.post(
        reverse("accounts:login"),
        {"email": "eng1@orascom.local", "password": strong_password},
    )
    assert login_resp.status_code == 302
    assert login_resp.url == reverse("accounts:first_login_password")

    # Protected dashboard redirects back to first-login password change
    dash_resp = client.get(reverse("engineer:dashboard"))
    assert dash_resp.status_code == 302
    assert dash_resp.url == reverse("accounts:first_login_password")

    # Reusing temporary initial password must be rejected
    reuse_resp = client.post(
        reverse("accounts:first_login_password"),
        {
            "current_password": strong_password,
            "new_password": strong_password,
            "confirm_new_password": strong_password,
        },
    )
    assert reuse_resp.status_code == 400

    # Valid password rotation clears must_change_password
    ok_resp = client.post(
        reverse("accounts:first_login_password"),
        {
            "current_password": strong_password,
            "new_password": alt_strong_password,
            "confirm_new_password": alt_strong_password,
        },
        follow=True,
    )
    assert ok_resp.status_code == 200
    eng.refresh_from_db()
    assert eng.must_change_password is False
    assert eng.password_changed_at is not None
    assert ok_resp.redirect_chain[-1][0] == reverse("engineer:dashboard")


@pytest.mark.django_db
def test_suspended_account_denied_and_active_session_revoked(strong_password, alt_strong_password):
    manager = CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    eng = CustomUser.objects.create_user(
        email="eng2@orascom.local",
        full_name="Engineer Two",
        password=alt_strong_password,
        created_by=manager,
        must_change_password=False,
    )

    eng_client = Client()
    assert eng_client.login(email="eng2@orascom.local", password=alt_strong_password)
    assert eng_client.get(reverse("engineer:dashboard")).status_code == 200

    mgr_client = Client()
    assert mgr_client.login(email="mgr@orascom.local", password=strong_password)
    suspend_resp = mgr_client.post(
        reverse("manager:engineer_suspend", kwargs={"pk": eng.id}),
        {"reason": "Left site assignment"},
    )
    assert suspend_resp.status_code == 302

    # Existing engineer session is now invalid / blocked
    blocked_resp = eng_client.get(reverse("engineer:dashboard"))
    assert blocked_resp.status_code == 302
    assert reverse("accounts:login") in blocked_resp.url

    # New login attempt is denied with 403
    login_denied = Client().post(
        reverse("accounts:login"),
        {"email": "eng2@orascom.local", "password": alt_strong_password},
    )
    assert login_denied.status_code == 403

    # Reactivation restores access
    reactivate_resp = mgr_client.post(
        reverse("manager:engineer_reactivate", kwargs={"pk": eng.id}),
    )
    assert reactivate_resp.status_code == 302
    assert eng_client.login(email="eng2@orascom.local", password=alt_strong_password)
    assert eng_client.get(reverse("engineer:dashboard")).status_code == 200


@pytest.mark.django_db
def test_engineer_rbac_blocks_manager_routes_and_other_engineers_data(strong_password):
    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    eng1 = CustomUser.objects.create_user(
        email="eng1@orascom.local",
        full_name="Engineer One",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    eng2 = CustomUser.objects.create_user(
        email="eng2@orascom.local",
        full_name="Engineer Two",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )
    # Attach private avatar to eng2
    from django.core.files.base import ContentFile

    eng2.engineer_profile.profile_picture.save("avatar.jpg", ContentFile(_make_jpeg_bytes()), save=True)

    c1 = Client()
    assert c1.login(email="eng1@orascom.local", password=strong_password)

    # Manager-only routes forbidden to engineers
    for url in (
        reverse("manager:dashboard"),
        reverse("manager:engineer_list"),
        reverse("manager:engineer_create"),
        reverse("manager:engineer_detail", kwargs={"pk": eng2.id}),
        reverse("audit:list"),
        reverse("performance:manager_index"),
        reverse("activity_history:manager_all"),
        reverse("company_procedures:library"),
    ):
        assert c1.get(url).status_code == 403

    # Engineer cannot create accounts via POST either
    assert (
        c1.post(
            reverse("manager:engineer_create"),
            {
                "full_name": "Rogue User",
                "email": "rogue@orascom.local",
                "initial_password": strong_password,
                "confirm_initial_password": strong_password,
            },
        ).status_code
        == 403
    )

    # Engineer cannot access another engineer's private avatar
    assert c1.get(reverse("profiles:private_avatar", kwargs={"user_id": eng2.id})).status_code == 403

    # Engineer can access own private avatar if uploaded, Manager can access eng2 avatar
    mgr_client = Client()
    assert mgr_client.login(email="mgr@orascom.local", password=strong_password)
    avatar_resp = mgr_client.get(reverse("profiles:private_avatar", kwargs={"user_id": eng2.id}))
    assert avatar_resp.status_code == 200
    assert avatar_resp["Content-Type"] == "image/jpeg"


@pytest.mark.django_db
def test_login_rate_limiting_and_security_headers_and_audit_immutability(strong_password):
    CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    client = Client()
    for _ in range(8):
        r = client.post(
            reverse("accounts:login"),
            {"email": "mgr@orascom.local", "password": "WrongPassword123!"},
        )
        assert r.status_code == 401

    locked = client.post(
        reverse("accounts:login"),
        {"email": "mgr@orascom.local", "password": strong_password},
    )
    assert locked.status_code == 429
    assert locked["X-Content-Type-Options"] == "nosniff"
    assert locked["Referrer-Policy"] == "same-origin"
    assert "script-src 'self'" in locked["Content-Security-Policy"]
    assert "no-store" in locked["Cache-Control"]

    ev = AuditLog.objects.first()
    assert ev is not None
    with pytest.raises(PermissionError):
        ev.delete()
    with pytest.raises(PermissionError):
        ev.action = "TAMPERED"
        ev.save()
    with pytest.raises(PermissionError):
        AuditLog.objects.all().delete()


@pytest.mark.django_db
def test_manager_password_reset_rearms_first_login_and_private_storage_blocks_public_url(
    strong_password, alt_strong_password
):
    from config.storage import private_media_storage

    with pytest.raises(PermissionError):
        private_media_storage.url("avatars/secret.jpg")

    mgr = CustomUser.objects.create_manager(
        email="mgr@orascom.local",
        full_name="HSE Manager",
        password=strong_password,
    )
    eng = CustomUser.objects.create_user(
        email="eng.reset@orascom.local",
        full_name="Engineer Reset",
        password=strong_password,
        created_by=mgr,
        must_change_password=False,
    )

    eng_client = Client()
    assert eng_client.login(email="eng.reset@orascom.local", password=strong_password)
    assert eng_client.get(reverse("engineer:dashboard")).status_code == 200

    mgr_client = Client()
    assert mgr_client.login(email="mgr@orascom.local", password=strong_password)
    reset_resp = mgr_client.post(
        reverse("manager:engineer_reset_password", kwargs={"pk": eng.id}),
        {
            "new_temporary_password": alt_strong_password,
            "confirm_temporary_password": alt_strong_password,
        },
    )
    assert reset_resp.status_code == 302
    eng.refresh_from_db()
    assert eng.must_change_password is True

    # Existing session invalidated; new login forces first-login password rotation
    assert reverse("accounts:login") in eng_client.get(reverse("engineer:dashboard")).url
    new_login = Client().post(
        reverse("accounts:login"),
        {"email": "eng.reset@orascom.local", "password": alt_strong_password},
    )
    assert new_login.status_code == 302
    assert new_login.url == reverse("accounts:first_login_password")

