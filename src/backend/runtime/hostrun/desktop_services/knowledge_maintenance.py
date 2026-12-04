"""Recognize conversation maintenance and read its fixed material scope."""
import os
import re
from pathlib import Path

from hostrun.agent_service import CommandError


TERM_UPDATE = 'update-term'
COMMAND_PATTERN = re.compile(r'(?<!\S)/(update-term)(?!\S)')
TEXT_SUFFIXES = {'.txt', '.md', '.csv', '.json', '.yaml', '.yml', '.html', '.htm', '.rst'}


def maintenance_commands(text):
    return list(dict.fromkeys(COMMAND_PATTERN.findall(text)))


def _read_material(path):
    if path.suffix.lower() == '.pdf':
        import pymupdf

        with pymupdf.open(path) as document:
            if document.needs_pass:
                raise ValueError('encrypted PDF')
            pages = [page.get_text() for page in document]
        if not pages or any(not page.strip() for page in pages):
            raise ValueError('missing page text')
        return '\n\n'.join(pages)
    if path.suffix.lower() not in TEXT_SUFFIXES:
        raise ValueError('unsupported material')
    return path.read_text(encoding='utf-8-sig')


def scan_materials(workspace, directory, *, formal=False):
    workspace = Path(workspace).resolve()
    directory = (workspace / directory).resolve()
    if not directory.is_relative_to(workspace) or not directory.is_dir():
        raise CommandError('invalid_location', '请选择工作区内可读取的目录。')
    materials = []
    omitted = []

    def walk_error(error):
        omitted.append(Path(error.filename).relative_to(workspace).as_posix())

    for root, dirs, files in os.walk(directory, onerror=walk_error):
        root = Path(root)
        for name in sorted(dirs):
            path = root / name
            if formal and name.casefold() in {'.horizon', 'tmp'}:
                dirs.remove(name)
            elif path.resolve() != path:
                omitted.append(path.relative_to(workspace).as_posix())
                dirs.remove(name)
        dirs.sort()
        for name in sorted(files):
            path = root / name
            relative = path.relative_to(workspace).as_posix()
            try:
                if path.resolve() != path:
                    raise ValueError('linked material')
                materials.append({'path': relative, 'text': _read_material(path)})
            except (OSError, RuntimeError, ValueError):
                omitted.append(relative)
    return materials, sorted(omitted)
