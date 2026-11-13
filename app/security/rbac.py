"""Multi-Layer Security: Identity Platform, GCP OIDC IAM & Role-Based Access Control (RBAC).

Roles defined in Functional Architecture Document Section 10.1:
- CSR: Create requests, view quotes, provide missing data
- RATING_SPECIALIST: Review, approve, reject, and override quotes (+ CSR permissions)
- ADMIN: Manage/upload real-time tariff, zone, fuel, and reference data (+ Specialist permissions)
- AUDITOR: Read-only access to quotes, metrics, and tamper-evident decision logs
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Iterable, Optional

from fastapi import Header, HTTPException, status

from app.models.schemas import UserRole


@dataclass(frozen=True)
class AuthenticatedPrincipal:
    user_id: str
    email: str
    role: UserRole
    auth_method: str  # GCP_IAP | GCP_OIDC_IAM | BEARER_TOKEN | DEMO_HEADER


# Demo token directory (in Cloud Run production, Identity Platform / OIDC / IAP JWT headers take precedence)
DEMO_TOKENS = {
    "tok-csr-demo": ("usr-csr-01", "csr.agent@ttlh-logistics.com", UserRole.CSR),
    "tok-specialist-demo": ("usr-spec-01", "rating.specialist@ttlh-logistics.com", UserRole.RATING_SPECIALIST),
    "tok-admin-demo": ("usr-adm-01", "tariff.admin@ttlh-logistics.com", UserRole.ADMIN),
    "tok-auditor-demo": ("usr-aud-01", "compliance.auditor@ttlh-logistics.com", UserRole.AUDITOR),
}


def _try_parse_google_oidc_or_identity_platform_jwt(token: str) -> Optional[tuple[str, str]]:
    """Extract (email/sub, auth_method) from Google Identity Platform JWT or Cloud Run Google OIDC JWT."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    try:
        padded = parts[1] + "=" * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        iss = str(payload.get("iss", ""))
        if iss.startswith("https://securetoken.google.com/") or "identitytoolkit" in iss:
            ident = str(payload.get("email") or payload.get("user_id") or payload.get("sub") or "identity-platform-user")
            return ident, "GCP_IDENTITY_PLATFORM"
        if iss in ("https://accounts.google.com", "accounts.google.com"):
            ident = str(payload.get("email") or payload.get("sub") or "gcp-iam-user@googlecloud")
            return ident, "GCP_OIDC_IAM"
    except Exception:
        return None
    return None


def _resolve_requested_role(x_user_role: Optional[str], default: UserRole = UserRole.RATING_SPECIALIST) -> UserRole:
    if not x_user_role:
        return default
    normalized = x_user_role.strip().upper()
    if normalized not in UserRole.__members__:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Unrecognized role '{x_user_role}'. Valid roles: {[r.value for r in UserRole]}",
        )
    return UserRole[normalized]


def resolve_principal(
    authorization: Optional[str] = Header(default=None),
    x_user_role: Optional[str] = Header(default=None),
    x_user_email: Optional[str] = Header(default=None),
    x_goog_authenticated_user_email: Optional[str] = Header(default=None),
    x_apigee_api_key: Optional[str] = Header(default=None),
    x_agent_identity: Optional[str] = Header(default=None),
) -> AuthenticatedPrincipal:
    """Resolve caller identity from GCP Identity Platform, IAP, Cloud Run OIDC, Apigee Gateway, Agent Identity, or Workbench header."""
    from app.config import get_settings

    cfg = get_settings()

    # Optional Apigee API Management Gateway key verification when enforced via Secret Manager
    if x_apigee_api_key and cfg.apigee_gateway_api_key and x_apigee_api_key != cfg.apigee_gateway_api_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Apigee Gateway API Key (verified via Google Secret Manager).",
        )

    if x_goog_authenticated_user_email:
        clean_email = x_goog_authenticated_user_email.split(":")[-1]
        role_val = _resolve_requested_role(x_user_role, UserRole.RATING_SPECIALIST)
        return AuthenticatedPrincipal(
            user_id=clean_email,
            email=clean_email,
            role=role_val,
            auth_method="GCP_IAP",
        )

    if x_agent_identity:
        role_val = _resolve_requested_role(x_user_role, UserRole.CSR)
        return AuthenticatedPrincipal(
            user_id=x_agent_identity,
            email=f"{x_agent_identity}@agent-identity.gcp",
            role=role_val,
            auth_method="GCP_AGENT_WORKLOAD_IAM",
        )

    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
        if token in DEMO_TOKENS:
            uid, email, role = DEMO_TOKENS[token]
            return AuthenticatedPrincipal(user_id=uid, email=email, role=role, auth_method="BEARER_TOKEN")

        parsed = _try_parse_google_oidc_or_identity_platform_jwt(token)
        if parsed:
            jwt_email, auth_method = parsed
            role_val = _resolve_requested_role(x_user_role, UserRole.RATING_SPECIALIST)
            return AuthenticatedPrincipal(
                user_id=jwt_email,
                email=x_user_email or jwt_email,
                role=role_val,
                auth_method=auth_method,
            )

        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Bearer token.",
        )

    role = _resolve_requested_role(x_user_role, UserRole.RATING_SPECIALIST)
    default_emails = {
        UserRole.CSR: "csr.agent@ttlh-logistics.com",
        UserRole.RATING_SPECIALIST: "rating.specialist@ttlh-logistics.com",
        UserRole.ADMIN: "tariff.admin@ttlh-logistics.com",
        UserRole.AUDITOR: "compliance.auditor@ttlh-logistics.com",
    }
    email = x_user_email or default_emails[role]
    return AuthenticatedPrincipal(
        user_id=f"demo-{role.value.lower()}",
        email=email,
        role=role,
        auth_method="DEMO_HEADER",
    )


def require_roles(principal: AuthenticatedPrincipal, allowed: Iterable[UserRole], action_label: str) -> None:
    allowed_set = set(allowed)
    if principal.role not in allowed_set:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"Access denied for action '{action_label}': role '{principal.role.value}' "
                f"is not in permitted roles {[r.value for r in allowed_set]}."
            ),
        )
