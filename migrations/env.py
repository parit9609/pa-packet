"""Runs the migrations in versions/ on the app's own database: the one pa_packet/db.py uses."""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

from pa_packet import db

if context.config.config_file_name:  # the alembic command; not when tests run a migration
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def url():
    """db.py's database as SQLAlchemy names it: postgresql+psycopg://... (psycopg 3) or sqlite:///path."""
    if db.DATABASE_URL:
        return "postgresql+psycopg://" + db.DATABASE_URL.split("://", 1)[1]  # keeps ?sslmode=require for Neon
    db.DB.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{db.DB.as_posix()}"


if context.is_offline_mode():  # alembic upgrade head --sql: print the SQL instead of running it
    context.configure(url=url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = create_engine(url())
    try:
        with engine.connect() as connection:
            context.configure(connection=connection)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
