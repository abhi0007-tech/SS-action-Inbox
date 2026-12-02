from sqlalchemy import inspect, text


def migrate_ownership(engine):
    """Add ownership to the existing SQLite schema without claiming old data."""
    with engine.begin() as connection:
        columns = {column["name"] for column in inspect(connection).get_columns("screenshots")}
        if "owner_id" not in columns:
            connection.execute(text("ALTER TABLE screenshots ADD COLUMN owner_id INTEGER REFERENCES users(id)"))
        connection.execute(text("CREATE INDEX IF NOT EXISTS ix_screenshots_owner_id ON screenshots (owner_id)"))
