"""Delete through pinned Windows handles, never a re-resolved pathname."""
import ctypes
import os
import sys
import uuid
from ctypes import wintypes as w
from contextlib import ExitStack, contextmanager
from pathlib import Path


def io_path(path):
    """Extended Windows path for IO only; keep enrollment/comparisons canonical."""
    path = Path(path)
    if os.name != 'nt':
        return path
    value = os.path.abspath(path)
    if value.startswith('\\\\?\\'):
        return Path(value)
    if value.startswith('\\\\'):
        return Path('\\\\?\\UNC\\' + value[2:])
    return Path('\\\\?\\' + value)


if os.name == 'nt':
    import ctypes as _ctypes
    from ctypes import wintypes as _windows_types

    class _LeaseOverlapped(_ctypes.Structure):
        """One stable OVERLAPPED ABI type shared by nested native leases."""
        _fields_ = [('Internal', _ctypes.c_size_t), ('InternalHigh', _ctypes.c_size_t),
                    ('Offset', _windows_types.DWORD), ('OffsetHigh', _windows_types.DWORD),
                    ('Event', _windows_types.HANDLE)]


@contextmanager
def lock_native_file(handle, *, exclusive=False):
    """Lock the byte range of an already-open Windows file handle."""
    import ctypes
    from ctypes import wintypes as w
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.LockFileEx.argtypes = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.POINTER(_LeaseOverlapped)]
    api.UnlockFileEx.argtypes = [w.HANDLE, w.DWORD, w.DWORD, w.DWORD, ctypes.POINTER(_LeaseOverlapped)]
    overlap = _LeaseOverlapped()
    acquired = bool(api.LockFileEx(handle, 1 | (2 if exclusive else 0), 0, 1, 0, ctypes.byref(overlap)))
    if not acquired and ctypes.get_last_error() != 33:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield acquired
    finally:
        if acquired:
            api.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(overlap))


def publish_registration_snapshot(path, payload):
    """Publish one protected registration; never use POSIX replace for owned files."""
    path = Path(path)
    with pin_ancestors(path.parent), ExitStack() as held:
        parent = PinnedEntry(path.parent)
        held.callback(parent.close)
        temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
        source = PinnedEntry(temporary, create_parent=parent, create_file=True, writable=True)
        held.callback(source.close)
        source.write_bytes(payload)
        # A single namespace operation keeps pre-existing shared readers on the
        # old file. Unsupported filesystems/OS versions fail without a fallback.
        class RenameInfoEx(ctypes.Structure):
            _fields_ = [('Flags', w.DWORD), ('RootDirectory', w.HANDLE),
                        ('FileNameLength', w.DWORD), ('FileName', w.WCHAR * 1)]
        name = str(io_path(path)).encode('utf-16-le')
        buffer = ctypes.create_string_buffer(max(ctypes.sizeof(RenameInfoEx), RenameInfoEx.FileName.offset + len(name) + 2))
        info = RenameInfoEx.from_buffer(buffer)
        replace_if_exists, posix_semantics, file_rename_info_ex = 1, 2, 22
        info.Flags = replace_if_exists | posix_semantics
        info.FileNameLength = len(name)
        ctypes.memmove(ctypes.addressof(buffer) + RenameInfoEx.FileName.offset, name, len(name))
        if not source.api.SetFileInformationByHandle(source.handle, file_rename_info_ex, buffer, len(buffer)):
            raise ctypes.WinError(ctypes.get_last_error())


class PinnedEntry:
    def __init__(self, path, *, delete=False, create_parent=None, create_share=1, create_delete=True, writable=False, create_file=False, read_only_share=False):
        self.path = Path(path)
        self.api = ctypes.WinDLL('kernel32', use_last_error=True)
        self.api.CreateFileW.argtypes = [w.LPCWSTR, w.DWORD, w.DWORD, ctypes.c_void_p,
                                        w.DWORD, w.DWORD, w.HANDLE]
        self.api.CreateFileW.restype = w.HANDLE
        self.api.CloseHandle.argtypes = [w.HANDLE]
        self.api.GetFileInformationByHandleEx.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        self.api.SetFileInformationByHandle.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
        # No delete sharing: this entry cannot be renamed or replaced while pinned.
        if create_parent is not None:
            self.handle = _create_entry(create_parent.handle, self.path.name, create_share, create_delete,
                                            directory=not create_file, writable=writable)
        else:
            self.handle = self.api.CreateFileW(str(io_path(self.path)), 0x81 | (2 if writable else 0) | (0x10000 if delete else 0),
                                              1 if read_only_share else 3, None, 3, 0x02200000, None)
        if self.handle == ctypes.c_void_p(-1).value:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            attributes = (w.DWORD * 2)()
            if not self.api.GetFileInformationByHandleEx(self.handle, 9, attributes, ctypes.sizeof(attributes)):
                raise ctypes.WinError(ctypes.get_last_error())
            if attributes[0] & 0x400:
                raise ValueError('Reparse points are not owned deletion targets')
            self.directory = bool(attributes[0] & 0x10)
        except BaseException:
            self.close()
            raise

    def close(self):
        if self.handle is not None:
            self.api.CloseHandle(self.handle)
            self.handle = None

    def delete(self):
        disposition = ctypes.c_ubyte(1)
        if not self.api.SetFileInformationByHandle(self.handle, 4, ctypes.byref(disposition), 1):
            raise ctypes.WinError(ctypes.get_last_error())
        self.close()

    def write_bytes(self, payload, *, append=False):
        self.api.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, ctypes.c_void_p, w.DWORD]
        self.api.WriteFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
        self.api.SetEndOfFile.argtypes = [w.HANDLE]
        self.api.FlushFileBuffers.argtypes = [w.HANDLE]
        if not self.api.SetFilePointerEx(self.handle, 0, None, 2 if append else 0):
            raise ctypes.WinError(ctypes.get_last_error())
        buffer = ctypes.create_string_buffer(payload)
        written = w.DWORD()
        if not self.api.WriteFile(self.handle, buffer, len(payload), ctypes.byref(written), None) or written.value != len(payload):
            raise ctypes.WinError(ctypes.get_last_error())
        if (not append and not self.api.SetEndOfFile(self.handle)) or not self.api.FlushFileBuffers(self.handle):
            raise ctypes.WinError(ctypes.get_last_error())

    def rename(self, destination):
        value = str(io_path(destination))
        class RenameInfo(ctypes.Structure):
            _fields_ = [('ReplaceIfExists', w.BOOL), ('RootDirectory', w.HANDLE),
                        ('FileNameLength', w.DWORD), ('FileName', w.WCHAR * (len(value) + 1))]
        info = RenameInfo()
        info.FileNameLength = len(value.encode('utf-16-le'))
        info.FileName = value
        if not self.api.SetFileInformationByHandle(self.handle, 3, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())


def _create_entry(parent_handle, name, share, delete, *, directory=True, writable=False):
    """FILE_CREATE atomically returns a new file/directory under the pinned parent."""
    if os.name != 'nt' or sys.getwindowsversion().major < 10:
        raise OSError('Standalone test cleanup requires Windows 10 or later')
    if not name or name in ('.', '..') or any(c in name for c in '/\\:'):
        raise ValueError('Entry name must be one component')
    class UnicodeString(ctypes.Structure):
        _fields_ = [('Length', w.USHORT), ('MaximumLength', w.USHORT), ('Buffer', w.LPWSTR)]
    class Attributes(ctypes.Structure):
        _fields_ = [('Length', w.ULONG), ('RootDirectory', w.HANDLE),
                    ('ObjectName', ctypes.POINTER(UnicodeString)), ('Attributes', w.ULONG),
                    ('SecurityDescriptor', ctypes.c_void_p), ('SecurityQualityOfService', ctypes.c_void_p)]
    class IoStatus(ctypes.Structure):
        _fields_ = [('Status', ctypes.c_void_p), ('Information', ctypes.c_size_t)]
    text = ctypes.create_unicode_buffer(name)
    text_size = len(name.encode('utf-16-le'))
    string = UnicodeString(text_size, text_size + 2, ctypes.cast(text, w.LPWSTR))
    attrs = Attributes(ctypes.sizeof(Attributes), parent_handle, ctypes.pointer(string), 0x40, None, None)
    io = IoStatus()
    handle = w.HANDLE()
    api = ctypes.WinDLL('ntdll')
    api.NtCreateFile.argtypes = [ctypes.POINTER(w.HANDLE), w.DWORD, ctypes.POINTER(Attributes),
        ctypes.POINTER(IoStatus), ctypes.c_void_p, w.DWORD, w.DWORD, w.DWORD, w.DWORD, ctypes.c_void_p, w.DWORD]
    api.NtCreateFile.restype = w.LONG
    access = 0x100081 | (0x10000 if delete else 0) | (2 if writable else 0)
    status = api.NtCreateFile(ctypes.byref(handle), access, ctypes.byref(attrs), ctypes.byref(io),
                              None, 0x10 if directory else 0x80, share, 2, 0x21 if directory else 0x60, None, 0)
    if status < 0:
        api.RtlNtStatusToDosError.argtypes = [w.LONG]
        api.RtlNtStatusToDosError.restype = w.ULONG
        raise ctypes.WinError(api.RtlNtStatusToDosError(status))
    return handle.value


@contextmanager
def pin_ancestors(root, *, already_pinned=()):
    with ExitStack() as stack:
        for directory in reversed([Path(root), *Path(root).parents]):
            if directory in already_pinned:
                continue
            pin = PinnedEntry(directory)
            stack.callback(pin.close)
        yield


def read_blocks(pin):
    from ctypes import wintypes as w
    api = pin.api
    api.SetFilePointerEx.argtypes = [w.HANDLE, ctypes.c_longlong, ctypes.c_void_p, w.DWORD]
    api.ReadFile.argtypes = [w.HANDLE, ctypes.c_void_p, w.DWORD, ctypes.POINTER(w.DWORD), ctypes.c_void_p]
    if not api.SetFilePointerEx(pin.handle, 0, None, 0):
        raise ctypes.WinError(ctypes.get_last_error())
    buffer = ctypes.create_string_buffer(1 << 20)
    size = w.DWORD()
    while True:
        if not api.ReadFile(pin.handle, buffer, len(buffer), ctypes.byref(size), None):
            raise ctypes.WinError(ctypes.get_last_error())
        if not size.value:
            break
        yield buffer.raw[:size.value]
