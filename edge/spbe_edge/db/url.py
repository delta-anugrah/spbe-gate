from sqlalchemy.engine import make_url


def with_database(url: str, name: str) -> str:
    """The same Postgres server under another database name, its socket `?host=` kept as it is."""
    return make_url(url).set(database=name).render_as_string(hide_password=False)


def alembic_url(url: str) -> str:
    """The URL as Alembic's config takes it: `%` doubled, or configparser reads it as a variable."""
    return url.replace("%", "%%")
