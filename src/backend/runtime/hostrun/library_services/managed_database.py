"""SQLite connections to the shared desktop workspace."""
import sqlite3
from contextlib import contextmanager, closing

from hostrun.workspace_home import source_home


@contextmanager
def database_connection(home, *, factory=sqlite3.Connection):
    home = source_home(home)
    home.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(home / "horizon.sqlite3", factory=factory, uri=True)) as database:
        yield database
