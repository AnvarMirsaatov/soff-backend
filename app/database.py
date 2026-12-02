import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL") or "sqlite:///./listings.db"

# Render.com PostgreSQL URL fix:
# Render gives URLs starting with "postgres://", but SQLAlchemy 2.0 requires "postgresql://"
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

# SQLite specific connect_args
connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    echo=False,
    pool_pre_ping=True
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

class Base(DeclarativeBase):
    pass

def ensure_schema_compatibility(bind_engine=engine) -> None:
    """
    Eski versiyadagi ma'lumotlar bazasi jadvallarini yangi ustunlar bilan moslaydi.
    """
    inspector = inspect(bind_engine)
    table_names = set(inspector.get_table_names())

    with bind_engine.begin() as conn:
        if "categories" in table_names:
            cat_cols = {col["name"] for col in inspector.get_columns("categories")}
            if "level" not in cat_cols:
                conn.execute(text("ALTER TABLE categories ADD COLUMN level INTEGER NOT NULL DEFAULT 1"))
            if "parent_id" not in cat_cols:
                conn.execute(text("ALTER TABLE categories ADD COLUMN parent_id INTEGER"))

        if "listings" in table_names:
            listing_cols = {col["name"] for col in inspector.get_columns("listings")}
            # Agar eski v1 jadvali (category_id ustunisiz) bo'lsa, jadvallarni yangi sxema bilan qayta yaratamiz
            if "category_id" not in listing_cols:
                conn.execute(text("DROP TABLE IF EXISTS listing_images"))
                conn.execute(text("DROP TABLE IF EXISTS listings"))
            else:
                alter_statements = {
                    "inner_category_id": "ALTER TABLE listings ADD COLUMN inner_category_id INTEGER",
                    "subcategory_id": "ALTER TABLE listings ADD COLUMN subcategory_id INTEGER",
                    "short_description": "ALTER TABLE listings ADD COLUMN short_description VARCHAR(500)",
                    "file_format": "ALTER TABLE listings ADD COLUMN file_format VARCHAR(100)",
                    "views_count": "ALTER TABLE listings ADD COLUMN views_count INTEGER NOT NULL DEFAULT 0",
                }
                for col_name, stmt in alter_statements.items():
                    if col_name not in listing_cols:
                        conn.execute(text(stmt))

    Base.metadata.create_all(bind=bind_engine)

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
