"""Composition root of the HTTP layer.

Each business module owns its ``api.py`` (transport layer) and exposes a
single ``router``. This file is the only place where the application knows
about every router; ``main.py`` mounts this aggregate under ``/api/v1``.

Rules of the modular monolith:
- Modules never import another module's ``api.py`` or ``repository.py``.
- Cross-module communication goes through the other module's ``service.py``.
- Shared infrastructure lives in ``app/core``; shared domain rules in
  ``app/domain``.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.modules.alerts.api import router as alerts_router
from app.modules.assistant.api import router as assistant_router
from app.modules.audit.api import router as audit_router
from app.modules.auth.api import router as auth_router
from app.modules.cases.api import router as cases_router
from app.modules.dictionaries.api import router as dictionaries_router
from app.modules.documents.api import router as documents_router
from app.modules.notifications.api import router as notifications_router
from app.modules.ocr.api import router as ocr_router
from app.modules.rbac.api import router as rbac_router
from app.modules.reports.api import router as reports_router
from app.modules.tasks.api import router as tasks_router
from app.modules.taxonomy.api import router as taxonomy_router
from app.modules.tenants.api import router as tenants_router
from app.modules.treasury.api import router as treasury_router
from app.modules.users.api import router as users_router
from app.modules.workflows.api import router as workflows_router

api_router = APIRouter()

api_router.include_router(auth_router)
api_router.include_router(rbac_router)
api_router.include_router(users_router)
api_router.include_router(tenants_router)
api_router.include_router(dictionaries_router)
api_router.include_router(taxonomy_router)
api_router.include_router(cases_router)
api_router.include_router(documents_router)
api_router.include_router(ocr_router)
api_router.include_router(tasks_router)
api_router.include_router(workflows_router)
api_router.include_router(alerts_router)
api_router.include_router(notifications_router)
api_router.include_router(reports_router)
api_router.include_router(audit_router)
api_router.include_router(treasury_router)
api_router.include_router(assistant_router)

__all__ = ["api_router"]
