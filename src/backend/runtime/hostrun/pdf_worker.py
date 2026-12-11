"""Bounded PDF extraction child; never returns executable PDF content."""
import json
import sys
from pathlib import Path


def main():
    if sys.platform == 'win32':
        # A nested non-breakaway job limits this parser without changing the GUI job.
        import ctypes
        from ctypes import wintypes as w
        class Basic(ctypes.Structure):
            _fields_ = [('process_time',ctypes.c_longlong),('job_time',ctypes.c_longlong),('flags',w.DWORD),('min_ws',ctypes.c_size_t),('max_ws',ctypes.c_size_t),('active',w.DWORD),('affinity',ctypes.c_size_t),('priority',w.DWORD),('scheduling',w.DWORD)]
        class Extended(ctypes.Structure):
            _fields_ = [('basic',Basic),('io',ctypes.c_ulonglong*6),('process_memory',ctypes.c_size_t),('job_memory',ctypes.c_size_t),('peak_process',ctypes.c_size_t),('peak_job',ctypes.c_size_t)]
        api=ctypes.WinDLL('kernel32',use_last_error=True)
        api.CreateJobObjectW.argtypes=[ctypes.c_void_p,w.LPCWSTR]
        api.CreateJobObjectW.restype=w.HANDLE
        api.GetCurrentProcess.restype=w.HANDLE
        api.SetInformationJobObject.argtypes=[w.HANDLE,ctypes.c_int,ctypes.c_void_p,w.DWORD]
        api.AssignProcessToJobObject.argtypes=[w.HANDLE,w.HANDLE]
        handle=api.CreateJobObjectW(None,None)
        limits=Extended()
        limits.basic.flags=0x100 | 0x2
        limits.basic.process_time=20*10_000_000
        limits.process_memory=512*1024*1024
        if not handle or not api.SetInformationJobObject(handle,9,ctypes.byref(limits),ctypes.sizeof(limits)) or not api.AssignProcessToJobObject(handle,api.GetCurrentProcess()):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (512 * 1024 * 1024,) * 2)
        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    target = Path(sys.argv[-1])
    previous = json.loads(Path(sys.argv[2]).read_text(encoding='utf8'))['pages'] if len(sys.argv) == 4 else []
    with target.with_suffix('.jsonl').open('w', encoding='utf8') as journal:
        output = parse(Path(sys.argv[1]), journal, previous)
    target.write_text(json.dumps(output, ensure_ascii=False), encoding='utf8')


def parse(source, journal, previous):
    from contextlib import ExitStack
    import pymupdf
    from pypdf import PdfReader
    with ExitStack() as stack:
        primary = fallback = None
        try:
            primary = stack.enter_context(pymupdf.open(source, filetype='pdf'))
            if primary.needs_pass:
                return {'pages': [], 'reason': 'encrypted'}
        except (ValueError, RuntimeError):
            pass
        try:
            fallback = PdfReader(stack.enter_context(source.open('rb')), strict=False)
            if fallback.is_encrypted:
                return {'pages': [], 'reason': 'encrypted'}
        except Exception:
            pass
        if primary is None and fallback is None:
            return {'pages': [], 'reason': 'damaged_or_unsupported'}
        count = len(primary) if primary is not None else len(fallback.pages)
        if count > 2000:
            return {'pages': [], 'reason': 'page_limit'}
        print(count, file=journal, flush=True)
        remaining = 8 * 1024 * 1024
        pages = []
        for index in range(count):
            if len(previous) == count and previous[index]['reason'] != 'extraction_limit_or_failure':
                page = previous[index]
                remaining -= len(page['text'].encode('utf8'))
                print(json.dumps(page, ensure_ascii=False), file=journal, flush=True)
                pages.append(page)
                continue
            text, engine, reason = '', None, 'scan_or_empty_page'
            for name, parser in (('pymupdf', primary), ('pypdf', fallback)):
                if parser is None:
                    continue
                try:
                    value = (parser[index].get_text() if name == 'pymupdf' else parser.pages[index].extract_text()) or ''
                    if value.strip():
                        size = len(value.encode('utf8'))
                        if size > remaining:
                            reason = 'text_budget'
                            break
                        remaining -= size
                        text, engine, reason = value, name, None
                        break
                except Exception:
                    reason = 'page_extraction_failed'
            page = {'text': text, 'engine': engine, 'reason': reason}
            print(json.dumps(page, ensure_ascii=False), file=journal, flush=True)
            pages.append(page)
        complete = pages and all(p['text'] for p in pages)
        partial = any(p['text'] for p in pages)
        return {'pages': pages, 'reason': 'extraction_quality_unverified' if complete else
                'partial' if partial else 'scan_or_empty_page'}


if __name__ == '__main__':
    main()
