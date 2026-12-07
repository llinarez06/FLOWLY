"""Alembic environment configuration.

Reads DATABASE_URL from application settings so migrations respect the
same configuration source as the running app.
"""

from __future__ import annotations

from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context
from app.core.config import settings
from app.core.database import Base
from app.modules.audit.models import AuditEvent  # noqa: F401
from app.modules.cases.models import Case  # noqa: F401
from app.modules.documents.models import Document, DocumentVersion  # noqa: F401
from app.modules.rbac.models import Role, UserRole  # noqa: F401
from app.modules.reports.models import ReportDefinition  # noqa: F401
from app.modules.tasks.models import Task  # noqa: F401
from app.modules.taxonomy.models import CaseCategory, CaseDefinition  # noqa: F401

# Import models so metadata is populated
from app.modules.tenants.models import Tenant  # noqa: F401
from app.modules.treasury.models import (  # noqa: F401
    Account,
    AccountingMapping,
    FiscalConfig,
    FiscalInvoice,
    InventoryMovement,
    JournalEntry,
    JournalLine,
    PaymentRecord,
    Product,
    TreasuryOrder,
)
from app.modules.users.models import User  # noqa: F401
from app.modules.workflows.models import WorkflowDefinition, WorkflowInstance  # noqa: F401

config = context.config
# Las migraciones usan el rol dueño del esquema; la API usa un rol sin privilegios.
config.set_main_option(
    "sqlalchemy.url", settings.MIGRATION_DATABASE_URL or settings.DATABASE_URL
)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
