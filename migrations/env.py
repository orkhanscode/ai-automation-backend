from alembic import context
from sqlalchemy.schema import CreateSchema

from app.database.models import Base
from app.database.session import engine

schema = Base.metadata.schema


def include_name(name, type_, parent_names):
    # Autogenerate must never inspect/drop Supabase's auth, storage, or public tables.
    return name == schema if type_ == "schema" else True


if context.is_offline_mode():
    context.configure(
        url=engine.url,
        target_metadata=Base.metadata,
        literal_binds=True,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=schema,
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    with engine.connect() as connection:
        if schema:
            connection.execute(CreateSchema(schema, if_not_exists=True))
            connection.commit()
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=include_name,
            version_table_schema=schema,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()
