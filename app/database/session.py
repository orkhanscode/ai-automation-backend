from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.config import get_settings

url = get_settings().database_url
engine = create_engine(
    url,
    connect_args={"check_same_thread": False, "timeout": 30} if url.startswith("sqlite") else {},
    pool_pre_ping=True,
)
SessionLocal = sessionmaker(engine, expire_on_commit=False)
