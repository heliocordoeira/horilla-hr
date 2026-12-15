"""
Tenant-scoped JWT authentication for the API.

Why this exists
---------------
Tenant scoping in this project rests on a ContextVar: ``CompanyMiddleware``
resolves the caller's company and calls ``set_selected_company()``, and
``HorillaCompanyManager.get_queryset()`` reads it on every query.

That works for session-authenticated web requests. It does not apply on the
API path, because of ordering:

    MIDDLEWARE          -> CompanyMiddleware runs here, sees AnonymousUser
    view dispatch       -> DRF resolves the JWT here, user becomes known

``CompanyMiddleware._handle()`` returns early for unauthenticated requests, so
a token-authenticated request reaches the view with the ContextVar unset, and
``HorillaCompanyManager`` applies no company predicate when it is unset::

    if not filter_path or not company:
        return qs          # no company context -> no predicate added

This class sets the ContextVar at the moment the user is resolved, which is
the earliest point the company is knowable on a tokened request, so the API
path gets the same manager-level scoping the web path already has.

Scope
-----
This establishes the *manager-level* default scoping only. Per-viewset
``get_queryset`` filtering is still worth adding, because a manager default
can be bypassed by ``_base_manager``, ``entire()`` or raw SQL.
"""

from __future__ import annotations

import logging

from django.utils.translation import gettext_lazy as _
from rest_framework.authentication import BaseAuthentication
from rest_framework.exceptions import PermissionDenied
from rest_framework_simplejwt.authentication import JWTAuthentication

from horilla.horilla_middlewares import set_selected_company

logger = logging.getLogger(__name__)


def resolve_company_id(user):
    """The company a tokened request should be scoped to, or None.

    Mirrors ``CompanyMiddleware._get_user_default_company``: the employee's
    work-information company. There is no session on an API request, so the
    session's ``selected_company`` (and its "all" mode) has no equivalent
    here -- a token is scoped to the user's own company, which is the
    conservative reading.

    Superusers are left unscoped, matching the web path, where
    ``HorillaCompanyManager`` treats "all" as tenant-wide for them.
    """
    if user is None or not user.is_authenticated:
        return None
    if user.is_superuser:
        return None
    # Query the work-info row rather than traversing user.employee_get:
    # the reverse OneToOne is cached on the user instance, so a user object
    # loaded before its work info was written keeps returning a stale (or
    # null) company. A direct query cannot go stale, and it is one indexed
    # lookup either way.
    try:
        from employee.models import EmployeeWorkInformation

        return (
            EmployeeWorkInformation.objects.filter(
                employee_id__employee_user_id=user.pk
            )
            .values_list("company_id", flat=True)
            .first()
        )
    except Exception:
        # No employee record, no work info, or the app is unavailable.
        # Callers must read None as "cannot place this user", never as
        # "no restriction needed".
        logger.exception("Could not resolve company for user_id=%s", user.pk)
        return None


class TenantScopedJWTAuthentication(JWTAuthentication):
    """JWTAuthentication that also establishes tenant scope.

    DRF calls ``authenticate()`` during view dispatch, after all middleware.
    Setting the ContextVar here means every queryset built by the view -- and
    by anything it calls -- is company-filtered, without each of the 333
    endpoints having to remember.

    ``CompanyMiddleware.__call__`` resets the ContextVar in a ``finally``, so
    the value set here does not outlive the request even though it is set
    later in the cycle.
    """

    def authenticate(self, request):
        result = super().authenticate(request)
        if result is None:
            # No credentials offered; leave scope unset. DRF's IsAuthenticated
            # rejects the request before any queryset is built.
            return None

        user, validated_token = result
        company_id = resolve_company_id(user)
        if company_id is not None:
            set_selected_company(company_id)
        elif not user.is_superuser:
            # None means "cannot place this user", never "no restriction".
            # Proceeding would run HorillaCompanyManager with no predicate.
            logger.warning(
                "API request from user_id=%s has no resolvable company; refusing",
                getattr(user, "pk", None),
            )
            raise PermissionDenied(_("This account is not assigned to a company."))
        return user, validated_token


class TuriSyncServiceAuthentication(BaseAuthentication):
    """Service-to-service auth for the Flowplan (turi_plan) sync bridge.

    The bridge calls Project/Task endpoints on behalf of a company it already
    knows (platform_sync_outbox carries company_id), not on behalf of a human
    Horilla user. Forcing that through TenantScopedJWTAuthentication would mean
    creating a fake Employee/EmployeeWorkInformation row just so
    resolve_company_id() has something to resolve -- HR data that does not
    describe a real person. Instead: one real (passwordless) Django User for
    permission_required checks, a shared-secret header for auth (mirrors
    turi_plan's own serviceAuth.js / PLATFORM_SYNC_*_TOKEN convention), and the
    company scope comes directly from the header the bridge sends, since it is
    the only side that knows the mapping between the two systems' company ids.

    Tried before TenantScopedJWTAuthentication in DEFAULT_AUTHENTICATION_CLASSES
    would also work (DRF tries each class in order); placed after here so an
    ordinary user JWT is never shadowed by a missing/malformed service header.
    """

    def authenticate(self, request):
        token = request.headers.get("X-Turi-Service-Token")
        if not token:
            return None

        import secrets as _secrets

        from django.conf import settings

        expected = getattr(settings, "TURI_SYNC_SERVICE_TOKEN", "") or ""
        if not expected or not _secrets.compare_digest(token, expected):
            raise PermissionDenied(_("Invalid service token."))

        company_id = request.headers.get("X-Turi-Company-Id")
        if not company_id:
            raise PermissionDenied(_("X-Turi-Company-Id header is required."))

        from django.contrib.auth import get_user_model

        User = get_user_model()
        try:
            user = User.objects.get(username="turi-sync-bot", is_active=True)
        except User.DoesNotExist:
            raise PermissionDenied(_("Sync service account is not configured."))

        set_selected_company(int(company_id))
        return user, None
