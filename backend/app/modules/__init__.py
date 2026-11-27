"""Business modules of the GDD modular monolith.

Each folder is a bounded module with the same internal layers:

    api.py         -> HTTP transport (FastAPI router, status codes)
    schemas.py     -> Pydantic contracts (input/output)
    service.py     -> use cases and business rules (public interface)
    repository.py  -> SQLAlchemy persistence (private)
    models.py      -> ORM entities owned by the module

Dependency rule: a module may import another module's ``service`` and
``schemas``, but never its ``repository`` or ``api``.
"""
