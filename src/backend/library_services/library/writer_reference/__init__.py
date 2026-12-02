"""Python import path for the writer-reference source directory."""
from pathlib import Path

__path__ = [str(Path(__file__).resolve().parent.parent / "writer-reference")]
