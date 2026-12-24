"""Build the auth headers/query params injected into target-API requests (FR4.4).

Used by the executor (Prompt 10). The returned values are plaintext: they must only be
sent to the target API, and must pass through ``app.core.masking`` before being logged
or stored as evidence (CON-9).
"""

import base64
from dataclasses import dataclass, field

from app.models.enums import AuthLocation, AuthType
from app.models.project import Project
from app.services.project_service import load_secrets


@dataclass(frozen=True)
class AuthMaterial:
    """Headers and query parameters that authenticate a request to the target API."""

    headers: dict[str, str] = field(default_factory=dict)
    query: dict[str, str] = field(default_factory=dict)


def build_auth_material(project: Project) -> AuthMaterial:
    """Return the auth headers / query params for ``project``'s configuration (FR4.4).

    - bearer  -> ``Authorization: Bearer <token>``
    - api_key -> ``<param_name>: <value>`` header, or ``?<param_name>=<value>``
    - basic   -> ``Authorization: Basic base64(username:password)``
    - none    -> nothing
    """
    secrets = load_secrets(project)
    if project.auth_type is AuthType.BEARER:
        return AuthMaterial(headers={"Authorization": f"Bearer {secrets['token']}"})
    if project.auth_type is AuthType.API_KEY:
        name = project.auth_param_name or ""
        if project.auth_location is AuthLocation.QUERY:
            return AuthMaterial(query={name: secrets["value"]})
        return AuthMaterial(headers={name: secrets["value"]})
    if project.auth_type is AuthType.BASIC:
        raw = f"{secrets['username']}:{secrets['password']}".encode()
        return AuthMaterial(headers={"Authorization": f"Basic {base64.b64encode(raw).decode()}"})
    return AuthMaterial()
