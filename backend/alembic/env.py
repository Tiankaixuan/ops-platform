import os

config = context.config
db_url = os.getenv("DATABASE_URL", "postgresql+asyncpg://ops:ops_secret_2026@localhost:5432/ops_platform")
# Alembic needs sync driver for migrations
db_url = db_url.replace("+asyncpg", "")
config.set_main_option("sqlalchemy.url", db_url)

from app.models import Base
target_metadata = Base.metadata
