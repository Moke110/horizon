"""Workspace-local references selected by the conversation composer."""
import base64
import hashlib
import mimetypes
import os
import re
import uuid
from pathlib import Path
from urllib.parse import quote, unquote

from hostrun.agent_service import CommandError

FILE_TYPES = {'.pdf', '.html', '.htm', '.md', '.txt', '.csv', '.json', '.png', '.jpg', '.jpeg', '.webp'}


def workspace_key(directory):
    from hostrun.desktop_services.workspace_identity import inspect_workspace

    data = inspect_workspace(Path(directory).resolve())
    return data.get("id") or hashlib.sha256(os.path.normcase(str(directory)).encode()).hexdigest()[:24]


def _private_artifact_path(relative):
    parts = [part.casefold() for part in relative.parts]
    return (any(part in ('.horizon', '.horizon-agent') for part in parts) or (
        len(parts) >= 2 and parts[0] == 'tmp'
        and bool(re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}',parts[1]))
    ))


def file_candidates(workspace, query, cancelled=lambda: False):
    if not workspace:
        return
    root = Path(workspace)
    owner = workspace_key(root)
    for directory, folders, files in os.walk(root):
        if cancelled():
            return
        folders[:] = sorted(name for name in folders if not _private_artifact_path((Path(directory) / name).relative_to(root))
                            and (Path(directory) / name).resolve() == Path(directory) / name)
        for name in sorted(files):
            path = Path(directory) / name
            if path.suffix.lower() not in FILE_TYPES or path.resolve() != path or not path.is_file():
                continue
            relative = path.relative_to(root).as_posix()
            chars = iter(relative.casefold())
            if all(char in chars for char in query.casefold()):
                yield {'title': relative, 'target': '#horizon-local/' + owner + '/' + quote(relative, safe='')}


def referenced_files(workspace, text):
    root = Path(workspace)
    files = []
    total = 0
    for owner, encoded in dict.fromkeys(re.findall(r'\]\(#horizon-local/([a-f0-9]+)/([^()\s]+)\)', text)):
        path = root / unquote(encoded)
        if (owner != workspace_key(root) or not path.is_relative_to(root) or path.resolve() != path
                or _private_artifact_path(path.relative_to(root))
                or path.suffix.lower() not in FILE_TYPES or not path.is_file()):
            raise CommandError('invalid_reference', '引用文件不在当前工作区，请重新选择。')
        if len(files) >= 32:
            raise CommandError('invalid_reference', '一次最多可选 32 个文件。')
        try:
            with path.open('rb') as stream:
                data = stream.read(24 * 1024 * 1024 - total + 1)
        except OSError as error:
            raise CommandError('invalid_reference', '无法读取引用的工作区文件。') from error
        total += len(data)
        if total > 24 * 1024 * 1024:
            raise CommandError('invalid_reference', '引用文件总计超过 24 MiB。')
        files.append({'id': str(uuid.uuid5(uuid.NAMESPACE_URL, owner + '/' + encoded)), 'name': path.name,
                      'path': str(path), 'mime': mimetypes.guess_type(path)[0] or 'text/plain',
                      'data': base64.b64encode(data).decode()})
    return files

def reference_prompt(archive, themes, text, owners, *, token):
    import json
    entries = []
    pattern = r'\]\(#horizon-library/(document|report|theme)/([\w-]+)/([\w-]+)\)'
    for kind, identity, owner in dict.fromkeys(re.findall(pattern, text)):
        entry = {'kind': kind, 'id': identity, 'owner': owner}
        if owner != owners['pedia' if kind == 'theme' else 'archive']['identity']:
            entry['unavailable'] = True
        else:
            try:
                if kind == 'theme':
                    entry['content'] = themes.view(identity, token=token)
                elif kind == 'report':
                    entry['content'] = archive.open_report(identity, token=token)
                else:
                    package, data = archive.source_original(identity, token=token)
                    entry['content'] = package
                    if data:
                        media = package.get('document', {}).get('media_type', 'application/pdf')
                        if media == 'application/pdf':
                            entry['content'] = {k: v for k, v in package.items() if k not in ('original_text', 'text', 'pdf')}
                            entry['pdf_ref'] = 'archive:' + identity
                            entry['instruction'] = 'Use pdf_inspect and pdf_read_pages for this PDF.'
                        elif media.startswith('text/'):
                            entry['text'] = data.decode('utf-8-sig', errors='replace')
            except (CommandError, OSError, ValueError, RuntimeError):
                entry['unavailable'] = True
        entries.append(entry)
    return text + '\n\n引用内容：\n' + json.dumps(entries, ensure_ascii=False) if entries else text

def archive_images(archive, text, owner, *, token):
    """Include an image original in Pi's normal multimodal attachment manifest."""
    images = []
    for identity, source in dict.fromkeys(re.findall(r'\]\(#horizon-library/document/([\w-]+)/([\w-]+)\)', text)):
        if source != owner:
            continue
        document = archive.view_source(identity, token=token)
        media = document.get('media_type', '')
        if not media.startswith('image/'):
            continue
        _, data = archive.source_original(identity, token=token)
        if data:
            images.append({'id': str(uuid.uuid5(uuid.NAMESPACE_URL, source + '/' + identity)),
                           'path': document['file_path'], 'mime': media,
                           'data': base64.b64encode(data).decode()})
    return images
