"""Fingerprint immutable originals and read bounded windows from isolated extraction."""
import hashlib
import json
import os
import re
import subprocess
import sys
from common import file_lock
import tempfile
from pathlib import Path

MAX_FILE = 128 * 1024 * 1024
MAX_PAGES = 16
MAX_CHARS = 16_000


def _directory(home):
    return Path(home) / 'agent' / 'pdf-pages-v1'


def _recover_pages(output):
    journal = output.with_suffix('.jsonl')
    if not journal.is_file() or journal.stat().st_size > 32 * 1024 * 1024:
        raise ValueError('extraction_limit_or_failure')
    with journal.open('rb') as stream:
        count = int(stream.readline(16))
        if not 1 <= count <= 2000:
            raise ValueError('extraction_limit_or_failure')
        pages = []
        for line in stream:
            if not line.endswith(b'\n'):
                break
            pages.append(json.loads(line))
    if not pages:
        raise ValueError('extraction_limit_or_failure')
    pages.extend({'text': '', 'engine': None, 'reason': 'extraction_limit_or_failure'}
                 for _ in range(count - len(pages)))
    output.write_text(json.dumps({'pages': pages, 'reason': 'partial'}, ensure_ascii=False), encoding='utf8')


def inspect_pdf(data, home, *, timeout=25):
    if len(data) > MAX_FILE:
        raise ValueError('file_size_limit')
    digest = hashlib.sha256(data).hexdigest()
    cache = _directory(home)
    cache.mkdir(parents=True, exist_ok=True)
    target = cache / (digest + '.json')
    with file_lock(target.with_suffix('.lock')):
        previous = json.loads(target.read_text(encoding='utf8')) if target.exists() else None
        if previous is None or any(p['reason'] == 'extraction_limit_or_failure' for p in previous['pages']):
            try:
                _parse_to_cache(data, cache, target, timeout, previous)
            except (OSError, ValueError):
                if previous is None:
                    raise
        result = json.loads(target.read_text(encoding='utf8'))
    return {'sha256': digest, 'size': len(data), 'page_count': len(result['pages']),
            'reason': result['reason'], 'missing_count': sum(not page['text'] for page in result['pages'])}


def _parse_to_cache(data, cache, target, timeout, previous):
    with tempfile.TemporaryDirectory(dir=cache) as staging:
        source = Path(staging) / 'source.pdf'
        output = source.with_suffix('.json')
        source.write_bytes(data)
        worker = Path(__file__).resolve().parents[2] / 'runtime/hostrun/pdf_worker.py'
        args = [sys.executable, '-B', '-X', 'utf8', str(worker), str(source)]
        if previous:
            args.append(str(target))
        args.append(str(output))
        try:
            process = subprocess.run(args, env={**os.environ, 'OPENBLAS_NUM_THREADS':'1', 'OMP_NUM_THREADS':'1'},
                timeout=timeout, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if process.returncode:
                _recover_pages(output)
        except subprocess.TimeoutExpired:
            _recover_pages(output)
        if output.stat().st_size > 32*1024*1024:
            raise ValueError('extraction_limit_or_failure')
        if previous:
            result = json.loads(output.read_text(encoding='utf8'))
            if len(result['pages']) != len(previous['pages']):
                return
            for index, old in enumerate(previous['pages']):
                if old['reason'] != 'extraction_limit_or_failure':
                    result['pages'][index] = old
            output.write_text(json.dumps(result, ensure_ascii=False), encoding='utf8')
        os.replace(output, target)


def cached_pages(info, home):
    digest = info['sha256']
    if not isinstance(digest, str) or not re.fullmatch(r'[0-9a-f]{64}', digest):
        raise ValueError('invalid_pdf_fingerprint')
    return json.loads((_directory(home) / (digest + '.json')).read_text(encoding='utf8'))['pages']


def read_pages(info, home, *, start_page, page_count=4, offset=0, budget=MAX_CHARS):
    if (type(start_page) != int or not 1 <= start_page <= info['page_count']
            or type(page_count) != int or not 1 <= page_count <= MAX_PAGES
            or type(offset) != int or offset < 0 or type(budget) != int or not 1 <= budget <= MAX_CHARS):
        raise ValueError('invalid_page_range')
    pages = cached_pages(info, home)
    entries = []
    cursor = {'page': start_page, 'offset': offset}
    for number in range(start_page, min(len(pages) + 1, start_page + page_count)):
        record = pages[number - 1]
        text = record['text']
        if offset > len(text):
            raise ValueError('invalid_page_offset')
        chunk = text[offset:offset + budget]
        entries.append({**record, 'page': number, 'offset': offset, 'text': chunk})
        offset += len(chunk)
        budget -= len(chunk)
        if offset < len(text):
            cursor = {'page': number, 'offset': offset}
            break
        cursor = {'page': number + 1, 'offset': 0} if number < len(pages) else None
        offset = 0
        if not budget:
            break
    return {'sha256': info['sha256'], 'pages': entries, 'next': cursor}
