from alembic.config import Config
from sqlalchemy.engine import make_url

from spbe_edge.db.url import alembic_url, with_database


def test_a_tcp_server_gets_the_new_database() -> None:
    url = with_database("postgresql+asyncpg://postgres:@localhost:51234/postgres", "spbe_x")
    assert url == "postgresql+asyncpg://postgres:@localhost:51234/spbe_x"


def test_a_socket_server_keeps_its_socket_folder() -> None:
    # pgserver on Linux: no host in the URL, the socket folder in ?host=
    server = "postgresql+asyncpg://postgres:@/postgres?host=/runner/edge/.pgtest"
    parsed = make_url(with_database(server, "spbe_x"))
    assert (parsed.database, parsed.query["host"]) == ("spbe_x", "/runner/edge/.pgtest")


def test_alembic_reads_back_an_encoded_url_unchanged() -> None:
    url = with_database("postgresql+asyncpg://postgres:@/postgres?host=/runner/edge/.pgtest", "x")
    cfg = Config()
    cfg.set_main_option("sqlalchemy.url", alembic_url(url))
    assert cfg.get_main_option("sqlalchemy.url") == url
