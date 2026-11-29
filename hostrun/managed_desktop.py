"""Single desktop ownership and one-shot activation."""
from contextlib import contextmanager

from common import file_lock
from hostrun.workspace_home import source_home


@contextmanager
def desktop_lock(home):
    home = source_home(home)
    home.mkdir(parents=True, exist_ok=True)
    with file_lock(home / "desktop.lock", blocking=False) as acquired:
        yield acquired


def signal_activation(home):
    (source_home(home) / "desktop.activate").touch()


def consume_activation(home):
    signal = source_home(home) / "desktop.activate"
    try:
        signal.unlink()
    except FileNotFoundError:
        return False
    return True
