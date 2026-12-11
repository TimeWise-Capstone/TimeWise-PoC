from logging.config import fileConfig

import os
from pathlib import Path

from dotenv import dotenv_values

from app.infrastructure.database import create_database_engine

from app.infrastructure.orm_base import Base

# Import persistent models to register their tables with Base.metadata.

from app.infrastructure.models import (  # noqa: F401
    academic_task,
    account_registration_event,
    assessment,
    availability,
    commitment,
    course,
    external_identity,
    learning_resource,
    reminder_preference,
    resource_feedback,
    student,
    study_block,
    study_plan,
    study_plan_revision,
    study_session_report,
)


from alembic import context

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config

# Read the database URL from backend/.env so migrations run without
# loading variables into the terminal. Only TIMEWISE_DATABASE_URL is
# taken, and a value already set in the terminal wins.
_env_file_url = dotenv_values(
    Path(__file__).resolve().parents[1] / ".env"
).get("TIMEWISE_DATABASE_URL")
if _env_file_url and not os.environ.get("TIMEWISE_DATABASE_URL"):
    os.environ["TIMEWISE_DATABASE_URL"] = _env_file_url

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
# from myapp import mymodel
# target_metadata = mymodel.Base.metadata
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = os.environ.get("TIMEWISE_DATABASE_URL")

    if not url:
        raise RuntimeError(
            "TIMEWISE_DATABASE_URL must be configured."
        )
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()



def run_migrations_online() -> None:
    """Run migrations using the TimeWise database engine."""

    connectable = create_database_engine()

    try:
        with connectable.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
            )

            with context.begin_transaction():
                context.run_migrations()
    finally:
        connectable.dispose()



if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
