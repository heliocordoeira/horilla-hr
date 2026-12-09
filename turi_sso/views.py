"""Login unico Turi via OIDC real (Authorization Code + PKCE).

Mesmo design do adaptador ja implementado para o Frappe (financeiro.turi.work/
rh.turi.work antigo): a Plataforma Turi (plataforma.turi.work) e o Identity
Provider OIDC padrao ja usado pelo FlowPlan (RS256, PKCE S256 obrigatorio --
ver services/oidc_provider_service.py la). Este app (Turi.RH/Horilla) e um
client OIDC independente, com client_id/client_secret proprios, registrado em
oidc_provider_clients. Quem pode logar continua 100% decidido pela Plataforma
Turi (turi_app_access) -- aqui so consumimos o protocolo padrao.

Nao criamos nenhum sistema de autenticacao novo: o login real acontece via
django.contrib.auth.login(), a mesma primitiva que o login por senha do
proprio Horilla usa.
"""

import base64
import hashlib
import secrets
from urllib.parse import urlencode

import requests
from django.conf import settings
from django.contrib.auth import get_user_model, login
from django.http import HttpResponseRedirect
from django.urls import reverse
from django.views.decorators.http import require_GET

STATE_SESSION_KEY = "turi_oidc_pending"


def _platform_url():
    return getattr(settings, "TURI_PLATFORM_URL", "https://plataforma.turi.work").rstrip("/")


def _client_id():
    return getattr(settings, "TURI_OIDC_CLIENT_ID", None)


def _client_secret():
    return getattr(settings, "TURI_OIDC_CLIENT_SECRET", None)


def _redirect_uri(request):
    return request.build_absolute_uri(reverse("turi_sso:callback"))


def _fail(reason):
    return HttpResponseRedirect(f"/login?turi_sso_error={reason}")


@require_GET
def start(request):
    client_id = _client_id()
    if not client_id or not _client_secret():
        return _fail("nao_configurado")

    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(16)

    request.session[STATE_SESSION_KEY] = {
        "state": state,
        "code_verifier": verifier,
        "nonce": nonce,
    }

    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": _redirect_uri(request),
        "scope": "openid email profile groups",
        "state": state,
        "nonce": nonce,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return HttpResponseRedirect(f"{_platform_url()}/api/oidc/authorize?{urlencode(params)}")


def _ensure_local_user(claims):
    User = get_user_model()
    email = (claims.get("email") or "").strip().lower()
    if not email:
        return None
    name = claims.get("name") or email
    parts = name.split(" ", 1)
    first_name, last_name = parts[0], (parts[1] if len(parts) > 1 else "")

    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        is_admin_group = any(g.endswith("-admins") for g in claims.get("groups") or [])
        username = email.split("@")[0]
        base_username = username
        i = 1
        while User.objects.filter(username=username).exists():
            i += 1
            username = f"{base_username}{i}"

        user = User.objects.create(
            username=username,
            email=email,
            first_name=first_name,
            last_name=last_name,
            is_staff=is_admin_group,
            is_superuser=is_admin_group,
            is_active=True,
        )
        user.set_unusable_password()
        user.save()

    # Horilla logs out any authenticated user with no linked Employee record
    # (base/middleware.py). Its own "Initialize Database" wizard creates one
    # alongside every new superuser (base/views.py:initialize_database_user)
    # -- we mirror that minimally here for accounts provisioned via OIDC.
    if not hasattr(user, "employee_get"):
        from employee.models import Employee

        Employee.objects.create(
            employee_user_id=user,
            employee_first_name=first_name or email,
            employee_last_name=last_name,
            email=email,
            phone="",
        )

    return user


@require_GET
def callback(request):
    pending = request.session.pop(STATE_SESSION_KEY, None)
    error = request.GET.get("error")
    if error:
        return _fail(f"recusado_{error}")

    code = request.GET.get("code")
    state = request.GET.get("state")
    if not pending or not code or not state or state != pending.get("state"):
        return _fail("sessao_invalida")

    try:
        token_resp = requests.post(
            f"{_platform_url()}/api/oidc/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "redirect_uri": _redirect_uri(request),
                "client_id": _client_id(),
                "client_secret": _client_secret(),
                "code_verifier": pending["code_verifier"],
            },
            timeout=10,
        )
    except requests.RequestException:
        return _fail("falha_token")

    if token_resp.status_code != 200:
        return _fail("token_negado")

    access_token = token_resp.json().get("access_token")

    try:
        userinfo_resp = requests.get(
            f"{_platform_url()}/api/oidc/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
    except requests.RequestException:
        return _fail("falha_userinfo")

    if userinfo_resp.status_code != 200:
        return _fail("identidade_invalida")

    claims = userinfo_resp.json()
    user = _ensure_local_user(claims)
    if user is None:
        return _fail("sem_email")

    login(request, user, backend="base.auth_backends.CompanyScopedBackend")
    return HttpResponseRedirect("/")
