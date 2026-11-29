from native_registration import intercept_registration_publish, is_registration_write
from hostrun.cleanup import prepare_instance
from pathlib import Path
import pytest


@pytest.fixture
def tmp_path(tmp_path, monkeypatch):
    monkeypatch.setenv('LOCALAPPDATA', str(tmp_path))
    control = tmp_path / 'Horizon' / 'test-instances'
    control.mkdir(parents=True)
    return control


def test_new_test_instance_never_adopts_existing_installation(tmp_path):
    existing = tmp_path / 'existing'
    existing.mkdir()
    (existing / 'user.txt').write_text('preserve')
    first = prepare_instance(tmp_path)
    second = prepare_instance(tmp_path)
    assert first['root'] != second['root']
    assert (existing / 'user.txt').read_text() == 'preserve'
    assert first['status'] == 'prepared'
    assert first['code'] == first['root'] / 'app'
    assert first['home'] == first['root'] / 'data'


def test_cleanup_reports_repeat_outcomes_and_postverification_without_process_claim(tmp_path):
    import json
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    configure(instance['home'], provider='test', model='test', api_key='SECRET-POSTCHECK-MARKER')
    first = cleanup_instance(tmp_path, identity, tmp_path.parent / 'first-report', confirmation=identity)
    assert first['status'] == 'cleaned'
    assert next(row for row in first['items'] if row['path'] == 'data/agent/model.json')['status'] == 'deleted'
    assert first['postverification']['status'] == 'verified'
    assert first['process_evidence']['status'] == 'unknown'
    assert first['next_action'] == 'review_process_evidence'
    second = cleanup_instance(tmp_path, identity, tmp_path.parent / 'second-report', confirmation=identity)
    assert second['status'] == 'cleaned'
    assert all(row['status'] == 'already_absent' for row in second['items'])
    assert second['postverification']['status'] == 'verified'
    assert second['scope_complete'] is False
    assert json.loads((Path(second['report']) / 'cleanup.json').read_text()) == second
    assert 'SECRET-POSTCHECK-MARKER' not in json.dumps(first)


def test_cleanup_bounds_registration_reads_and_blocks_receipt_overwrite(tmp_path, monkeypatch):
    from hostrun import cleanup
    from hostrun.windows_cleanup import PinnedEntry
    from test_dist_install import _build

    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    cleanup.initialize_layout(tmp_path, identity)
    package = _build(tmp_path.parent / 'package')
    assert cleanup.install_test_package(
        tmp_path, identity, package['artifact']['path'], package['artifact']['sha256']
    )['status'] == 'ok'
    original_read = cleanup._read_registration
    original_delete = PinnedEntry.delete
    reads = []
    overwrite_attempts = []

    def read(path):
        reads.append(path)
        return original_read(path)

    def delete(pin):
        if not overwrite_attempts:
            overwrite_attempts.append(True)
            with pytest.raises(OSError):
                instance['registration'].write_bytes(b'changed')
            with pytest.raises(OSError):
                cleanup._write_registration(instance['registration'], original_read(instance['registration']))
        original_delete(pin)

    monkeypatch.setattr(cleanup, '_read_registration', read)
    monkeypatch.setattr(PinnedEntry, 'delete', delete)
    result = cleanup.cleanup_instance(tmp_path, identity, tmp_path.parent / 'report',
                                      confirmation=identity)
    assert result['status'] == 'cleaned'
    assert overwrite_attempts
    assert len(reads) <= 12
    assert result['postverification']['status'] == 'verified'


def test_cleanup_refuses_registered_file_beneath_replaced_parent(tmp_path, monkeypatch):
    from hostrun import cleanup
    from hostrun.embedded_agent import configure
    from hostrun.windows_cleanup import PinnedEntry

    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    cleanup.initialize_layout(tmp_path, identity)
    configure(instance['home'], provider='test', model='test', api_key='PRIVATE-REPLACEMENT-TEST')
    parent = instance['home'] / 'agent'
    file = parent / 'model.json'
    original_id = file.stat().st_ino
    old_parent = tmp_path.parent / 'original-agent'
    original_pin = PinnedEntry.__init__
    deletion_started = swapped = False

    def pin(entry, path, **options):
        nonlocal deletion_started, swapped
        if path == instance['registration'] and options.get('read_only_share'):
            deletion_started = True
        if deletion_started and path == parent and not swapped:
            parent.rename(old_parent)
            parent.mkdir()
            (old_parent / file.name).rename(file)
            swapped = True
        original_pin(entry, path, **options)

    monkeypatch.setattr(PinnedEntry, '__init__', pin)
    result = cleanup.cleanup_instance(tmp_path, identity, tmp_path.parent / 'report',
                                      confirmation=identity)
    assert swapped
    assert result['status'] == 'partial'
    assert file.stat().st_ino == original_id


def test_cleanup_outcomes_preserve_replacement_and_redact_unknown_names(tmp_path):
    import json
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    configure(instance['home'], provider='test', model='test', api_key='SECRET-CONTENT-MARKER')
    model = instance['home'] / 'agent/model.json'
    model.rename(tmp_path.parent / 'saved-model')
    model.write_text('SECRET-REPLACEMENT-CONTENT')
    (instance['root'] / 'SECRET-UNKNOWN-NAME').write_text('SECRET-UNKNOWN-CONTENT')
    result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity)
    assert result['status'] == 'partial'
    row = next(item for item in result['items'] if item.get('path') == 'data/agent/model.json')
    assert row['status'] == 'preserved' and row['reason'] == 'identity_mismatch'
    assert any(item.get('reason') == 'unknown' and 'name_digest' in item for item in result['items'])
    assert result['postverification']['status'] == 'residuals'
    assert result['next_action'] == 'resolve_blockers'
    assert model.read_text() == 'SECRET-REPLACEMENT-CONTENT'
    assert 'SECRET-' not in json.dumps(result)
    assert 'SECRET-' not in (Path(result['report']) / 'cleanup.json').read_text()


def test_cleanup_shared_file_failure_is_reported_without_exception_details(tmp_path):
    import json
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    from hostrun.windows_cleanup import PinnedEntry
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    configure(instance['home'], provider='test', model='test', api_key='SECRET-SHARING-CONTENT')
    pin = PinnedEntry(instance['home'] / 'agent/model.json')
    try:
        result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity)
    finally:
        pin.close()
    assert result['status'] == 'partial'
    row = next(item for item in result['items'] if item.get('path') == 'data/agent/model.json')
    assert row['status'] == 'failed' and row['reason'] == 'operation_incomplete'
    assert result['next_action'] == 'resolve_blockers'
    assert result['postverification']['status'] == 'residuals'
    assert 'SECRET-' not in json.dumps(result)


def test_cleanup_failed_final_listing_never_leaks_unknown_names(tmp_path, monkeypatch):
    import json
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    (instance['root'] / 'SECRET-UNKNOWN-NAME').write_text('private')
    original = Path.iterdir
    listings = []
    def iterdir(path):
        if str(path).removeprefix('\\\\?\\') == str(instance['root']):
            listings.append(True)
            if len(listings) == 2:
                raise OSError('SECRET-EXCEPTION-MESSAGE')
        return original(path)
    monkeypatch.setattr(Path, 'iterdir', iterdir)
    result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity)
    assert result['postverification']['status'] == 'failed'
    assert result['next_action'] == 'resolve_blockers'
    assert 'SECRET-' not in json.dumps(result)
    assert 'SECRET-' not in (Path(result['report']) / 'cleanup.json').read_text()


def test_cleanup_empty_directory_sharing_failure_is_not_reported_as_preserved(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.windows_cleanup import PinnedEntry
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    pin = PinnedEntry(instance['code'])
    try:
        result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity)
    finally:
        pin.close()
    row = next(item for item in result['items'] if item.get('path') == 'app')
    assert row['status'] == 'failed'
    assert row['reason'] == 'empty_directory_not_removed'
    assert result['next_action'] == 'resolve_blockers'


def test_cleanup_busy_gate_returns_unobserved_result_schema(tmp_path):
    from common import file_lock
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    with file_lock(tmp_path / (identity + '.gate'), blocking=False) as held:
        assert held
        result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity)
    assert result['reason'] == 'instance_busy'
    assert result['items'] == []
    assert result['postverification']['status'] == 'not_performed'
    assert result['process_evidence']['status'] == 'unknown'
    assert result['next_action'] == 'resolve_blockers'
    assert result['scope_complete'] is False


@pytest.mark.parametrize('replacement', ['directory', 'missing', 'dangling_junction'])
def test_keep_data_postcheck_refuses_changed_retained_container(tmp_path, monkeypatch, replacement):
    import subprocess
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    original = Path.iterdir
    listings = []
    def iterdir(path):
        if str(path).removeprefix('\\\\?\\') == str(instance['root']):
            listings.append(True)
            if len(listings) == 2:
                instance['home'].rename(tmp_path.parent / 'retained-original-data')
                if replacement == 'directory':
                    instance['home'].mkdir()
                elif replacement == 'dangling_junction':
                    target = tmp_path.parent / 'junction-target'
                    target.mkdir()
                    linked = subprocess.run(['cmd', '/c', 'mklink', '/J', str(instance['home']), str(target)], capture_output=True, text=True)
                    assert linked.returncode == 0, linked.stderr
                    target.rmdir()
        return original(path)
    monkeypatch.setattr(Path, 'iterdir', iterdir)
    result = cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity, mode='keep-data')
    assert result['status'] == 'partial'
    assert result['postverification']['status'] == 'failed'
    assert result['next_action'] == 'resolve_blockers'


@pytest.mark.parametrize('mode', ['full', 'keep-data'])
def test_cleanup_postreport_is_written_while_gate_and_exclusive_lease_are_held(tmp_path, monkeypatch, mode):
    import json, subprocess, sys
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    identity = instance['instance_id']
    initialize_layout(tmp_path, identity)
    original = Path.write_text
    observed = []
    script = '''
import json,sys
from pathlib import Path
from common import file_lock
from hostrun.cleanup import lifecycle_lock
with file_lock(Path(sys.argv[1])/(sys.argv[2]+'.gate'),blocking=False) as gate:
    with lifecycle_lock(Path(sys.argv[1])/(sys.argv[2]+'.lock'),exclusive=False) as lease:
        print(json.dumps([gate,lease]))
'''
    def write(path, text, *args, **kwargs):
        if path.name == 'cleanup.json':
            if mode == 'keep-data':
                with pytest.raises(OSError):
                    instance['home'].rename(tmp_path.parent / 'unexpected-move')
            process = subprocess.run([sys.executable, '-B', '-c', script, str(tmp_path), identity], capture_output=True, text=True, timeout=15)
            assert process.returncode == 0, process.stderr
            observed.append(json.loads(process.stdout))
        return original(path, text, *args, **kwargs)
    monkeypatch.setattr(Path, 'write_text', write)
    assert cleanup_instance(tmp_path, identity, tmp_path.parent / 'report', confirmation=identity, mode=mode)['status'] == ('cleaned' if mode == 'full' else 'uninstalled')
    assert observed == [[False, False]]


@pytest.mark.parametrize('root', [Path.home(), Path(Path.cwd().anchor)])
def test_refuses_shared_control_locations(root):
    with pytest.raises(ValueError, match='control root'):
        prepare_instance(root)


def test_preparation_refuses_report_or_suite_overlap(tmp_path):
    suite = tmp_path / 'suite'
    suite.mkdir()
    with pytest.raises(ValueError, match='overlap'):
        prepare_instance(tmp_path, protected_roots=[suite])


def test_preview_uses_fixed_instance_paths_not_registration_paths(tmp_path):
    import json
    from hostrun.cleanup import preview
    instance = prepare_instance(tmp_path)
    record = json.loads(instance['registration'].read_text())
    record['root'] = str(tmp_path / 'unrelated')
    instance['registration'].write_text(json.dumps(record))
    with pytest.raises(ValueError, match='registration'):
        preview(tmp_path, instance['instance_id'])


def test_preview_lists_preserved_data_and_requires_confirmation(tmp_path):
    from hostrun.cleanup import preview
    instance = prepare_instance(tmp_path)
    result = preview(tmp_path, instance['instance_id'], mode='keep-data')
    assert result['status'] == 'confirmation_required'
    assert str(instance['code']) in result['delete']
    assert str(instance['home']) in result['preserve']
    assert str(instance['registration']) in result['preserve']


def test_cleanup_lock_blocks_upgrade_before_recreating_deleted_home(tmp_path):
    from common import file_lock
    from hostrun.desktop_upgrade import upgrade
    instance = prepare_instance(tmp_path)
    with file_lock(tmp_path / (instance['instance_id'] + '.lock')):
        result = upgrade(instance['code'], instance['home'],
                         from_source='missing.zip', sha256='0' * 64)
    assert result == {'status': 'blocked', 'reason': 'instance_busy'}
    assert not instance['home'].exists()


def test_cleanup_lock_blocks_desktop_before_recreating_deleted_home(tmp_path):
    from common import file_lock
    import os
    import subprocess
    import sys
    instance = prepare_instance(tmp_path)
    with file_lock(tmp_path / (instance['instance_id'] + '.lock')):
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-c',
             'from hostrun.desktop import main; main()',
             '--code', str(instance['code']), '--archive', str(instance['archive'])],
            env={**os.environ, 'HORIZON_DATA_HOME': str(instance['home'])},
            capture_output=True, timeout=15)
    assert b'instance_busy' in result.stderr
    assert not instance['home'].exists()


@pytest.mark.parametrize('spelling', ['plain', 'parent', 'extended'])
def test_real_desktop_module_does_not_recreate_home_when_cleanup_busy(tmp_path, spelling):
    from common import file_lock
    import os
    import subprocess
    import sys
    instance = prepare_instance(tmp_path)
    home = str(instance['home'])
    if spelling == 'parent':
        home = str(instance['root'] / '..' / instance['instance_id'] / 'data')
    elif spelling == 'extended':
        home = '\\\\?\\' + home
    with file_lock(tmp_path / (instance['instance_id'] + '.lock')):
        result = subprocess.run(
            [sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
             '--code', str(instance['code']), '--archive', str(instance['archive'])],
            env={**os.environ, 'HORIZON_DATA_HOME': home},
            capture_output=True, timeout=3)
    assert result.returncode != 0
    assert not instance['home'].exists()


def test_missing_registration_cannot_bypass_upgrade_cleanup_lock(tmp_path):
    from hostrun.desktop_upgrade import upgrade
    instance = prepare_instance(tmp_path)
    instance['registration'].unlink()
    with pytest.raises(ValueError, match='registration'):
        upgrade(instance['code'], instance['home'],
                from_source='missing.zip', sha256='0' * 64)
    assert not instance['home'].exists()


def test_managed_upgrade_inventory_guard_applies_with_shared_desktop_lease(tmp_path):
    from hostrun.cleanup import instance_lock
    from hostrun.desktop_upgrade import upgrade
    from common import file_lock
    instance = prepare_instance(tmp_path)
    with instance_lock(instance['home']), file_lock(instance['home'] / 'desktop.lock'):
        result = upgrade(instance['code'], instance['home'],
                         from_source='missing.zip', sha256='0' * 64)
        assert result['reason'] == 'instance_busy'


def test_existing_uuid_shaped_home_is_not_claimed(tmp_path):
    from hostrun.desktop_upgrade import upgrade
    home = tmp_path.parent / 'ordinary' / '0123456789abcdef0123456789abcdef' / 'data'
    result = upgrade(tmp_path / 'application', home,
                     from_source='missing.zip', sha256='0' * 64)
    assert result['reason'] == 'source_not_found'


def test_replaced_instance_directory_is_not_owned(tmp_path):
    from hostrun.cleanup import preview
    instance = prepare_instance(tmp_path)
    instance['root'].rename(tmp_path / 'original-preserved')
    instance['root'].mkdir()
    with pytest.raises(ValueError, match='identity'):
        preview(tmp_path, instance['instance_id'])


def test_plain_forged_registration_is_not_authority(tmp_path):
    import json
    from hostrun.cleanup import preview
    instance = prepare_instance(tmp_path)
    instance['registration'].write_text(json.dumps({
        'schema_version': 1, 'instance_id': instance['instance_id'], 'state': 'prepared'}))
    with pytest.raises(ValueError, match='registration'):
        preview(tmp_path, instance['instance_id'])


def test_independent_report_handles_missing_application_without_copying_secrets(tmp_path):
    from hostrun.cleanup import collect_instance_report
    instance = prepare_instance(tmp_path)
    instance['home'].mkdir()
    (instance['home'] / 'model-config.json').write_text('SECRET-CREDENTIAL-MARKER')
    report = collect_instance_report(tmp_path, instance['instance_id'], tmp_path.parent / 'report')
    text = '\n'.join(p.read_text(encoding='utf-8') for p in report.iterdir() if p.is_file())
    assert 'SECRET-CREDENTIAL-MARKER' not in text
    assert (report / 'summary.md').exists()
    assert not instance['code'].exists()


def test_report_inside_instance_is_rejected_before_writing(tmp_path):
    from hostrun.cleanup import collect_instance_report
    instance = prepare_instance(tmp_path)
    with pytest.raises(ValueError, match='report'):
        collect_instance_report(tmp_path, instance['instance_id'], instance['root'] / 'report')
    assert not (instance['root'] / 'report').exists()


def test_layout_creation_records_children_and_refuses_preexisting_content(tmp_path):
    from hostrun.cleanup import initialize_layout, preview
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    assert instance['home'].is_dir()
    instance['home'].rename(instance['root'] / 'old-data')
    instance['home'].mkdir()
    with pytest.raises(ValueError, match='identity'):
        preview(tmp_path, instance['instance_id'])


def test_layout_never_adopts_existing_data(tmp_path):
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    instance['home'].mkdir()
    (instance['home'] / 'existing.txt').write_text('keep')
    with pytest.raises(ValueError, match='existing'):
        initialize_layout(tmp_path, instance['instance_id'])
    assert (instance['home'] / 'existing.txt').read_text() == 'keep'


def test_confirmed_cleanup_preserves_report_and_unknown_content(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='test', api_key='SECRET-MARKER')
    (instance['root'] / 'unknown.txt').write_text('preserve')
    report_root = tmp_path.parent / 'report'
    result = cleanup_instance(tmp_path, instance['instance_id'], report_root,
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert not (instance['home'] / 'agent' / 'model.json').exists()
    assert (instance['root'] / 'unknown.txt').read_text() == 'preserve'
    assert Path(result['report']).is_dir()
    assert instance['registration'].exists()


@pytest.mark.parametrize('name', ['model-config.json', 'horizon.sqlite3', 'horizon.sqlite3-wal',
                                 'horizon.sqlite3-shm', 'version.json'])
@pytest.mark.parametrize('replaced', [False, True])
def test_root_filename_alone_never_authorizes_cleanup(tmp_path, name, replaced):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    path = instance['home'] / name
    if replaced:
        path.write_text('ORIGINAL')
        path.rename(path.with_name(name + '.retained'))
    path.write_text('USER CONTENT')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert path.read_text() == 'USER CONTENT'
    assert 'data/' + name not in result['removed']


def test_managed_diagnostic_events_are_enrolled_before_append(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    record_event(instance['home'], 'desktop_started', pid=123)
    assert (instance['home'] / 'diagnostics' / 'events.jsonl').is_file()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'
    assert 'desktop_started' in (Path(result['report']) / 'events.jsonl').read_text()


def test_desktop_report_is_retained_outside_managed_instance(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event, export_report
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    record_event(instance['home'], 'desktop_started', pid=123)
    report = export_report(instance['home'], code=instance['code'])
    assert report.parent == tmp_path.parent / 'test-reports' / instance['instance_id']
    assert 'desktop_started' in (report / 'events.jsonl').read_text()
    assert not (instance['home'] / 'diagnostics' / 'reports').exists()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'cleanup-reports',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'
    assert (report / 'summary.md').is_file()


def test_previous_internal_reports_are_not_adopted_or_removed(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event, export_report
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    record_event(instance['home'], 'desktop_started')
    old = instance['home'] / 'diagnostics' / 'reports'
    old.mkdir()
    (old / 'user-report.txt').write_text('PRESERVE')
    report = export_report(instance['home'])
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'cleanup-reports',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert (old / 'user-report.txt').read_text() == 'PRESERVE'
    assert (report / 'summary.md').exists()


@pytest.mark.parametrize('level', ['root', 'instance'])
def test_desktop_report_refuses_redirected_retained_directory(tmp_path, level):
    import _winapi
    from hostrun.cleanup import initialize_layout
    from hostrun.diagnostics import export_report
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    external = tmp_path.parent / 'user-documents'
    external.mkdir()
    (external / 'keep.txt').write_text('USER DOCUMENT')
    root = tmp_path.parent / 'test-reports'
    link = root
    if level == 'instance':
        root.mkdir()
        link = root / instance['instance_id']
    _winapi.CreateJunction(str(external), str(link))
    with pytest.raises(ValueError, match='Reparse'):
        export_report(instance['home'])
    assert [path.name for path in external.iterdir()] == ['keep.txt']


def test_ordinary_desktop_report_default_location_is_unchanged(tmp_path):
    from hostrun.diagnostics import export_report
    home = tmp_path.parent / 'ordinary-home'
    report = export_report(home)
    assert report.parent == home / 'diagnostics' / 'reports'
    assert (report / 'summary.md').exists()


@pytest.mark.parametrize('entry', ['desktop', 'independent', 'cleanup'])
def test_managed_report_final_directory_cannot_be_replaced_before_write(tmp_path, monkeypatch, entry):
    import _winapi
    from hostrun.cleanup import initialize_layout
    from hostrun.diagnostics import export_report
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    external = tmp_path.parent / 'external'
    external.mkdir()
    original = Path.open
    attempted = []
    def open_file(path, *args, **kwargs):
        target = 'cleanup.json' if entry == 'cleanup' else 'events.jsonl'
        if path.name == target and path.parent.name.startswith('horizon-report-') and not attempted:
            folder = path.parent
            try:
                folder.rename(folder.with_name(folder.name + '.moved'))
            except PermissionError:
                attempted.append('blocked')
            else:
                attempted.append('replaced')
                _winapi.CreateJunction(str(external), str(folder))
        return original(path, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'open', open_file)
        if entry == 'desktop':
            report = export_report(instance['home'])
        elif entry == 'independent':
            from hostrun.cleanup import collect_instance_report
            report = collect_instance_report(tmp_path, instance['instance_id'], tmp_path.parent / 'reports')
        else:
            from hostrun.cleanup import cleanup_instance
            result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports',
                                      confirmation=instance['instance_id'])
            report = Path(result['report'])
    assert attempted == ['blocked']
    assert not list(external.iterdir())
    assert (report / 'summary.md').is_file()


def test_managed_diagnostic_rotation_keeps_bounded_owned_files(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    for number in range(1700):
        record_event(instance['home'], 'error', code='x' * 100, pid=number)
    folder = instance['home'] / 'diagnostics'
    assert (folder / 'events.jsonl').stat().st_size <= 263168
    assert (folder / 'events.previous.jsonl').is_file()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


@pytest.mark.parametrize('name', ['events.jsonl', 'events.previous.jsonl'])
def test_diagnostic_writer_and_cleanup_preserve_foreign_replacements(tmp_path, name):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    record_event(instance['home'], 'desktop_started', pid=123)
    path = instance['home'] / 'diagnostics' / name
    path.rename(path.with_name(name + '.retained'))
    path.write_text('USER FILE')
    record_event(instance['home'], 'desktop_exit', pid=123)
    assert path.read_text() == 'USER FILE'
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert path.read_text() == 'USER FILE'


def test_diagnostic_receipt_failure_does_not_write_unowned_events(tmp_path, monkeypatch):
    import os
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.diagnostics import record_event
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    calls = 0
    def replace(source, target):
        nonlocal calls
        if Path(target) == instance['registration']:
            calls += 1
            if calls == 2:
                raise OSError('receipt failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(replace, patch)
        record_event(instance['home'], 'desktop_started', pid=123)
    folder = instance['home'] / 'diagnostics'
    assert not list(folder.iterdir())
    record_event(instance['home'], 'desktop_exit', pid=123)
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_busy_inventory_drops_diagnostic_without_blocking_caller(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from common import file_lock
    from hostrun.cleanup import initialize_layout
    from hostrun.diagnostics import record_event
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    with ThreadPoolExecutor(max_workers=1) as pool:
        with file_lock(tmp_path / (instance['instance_id'] + '.inventory.lock')):
            pending = pool.submit(record_event, instance['home'], 'desktop_started', pid=123)
            assert pending.result(timeout=0.5) is None
    assert not (instance['home'] / 'diagnostics').exists()


def test_managed_agent_database_reopens_and_is_cleaned(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    service = AgentService(instance['home'], token='secret')
    task = service.create_task({'schema_version': 1, 'operation_id': 'create', 'title': 'TEST TITLE'}, token='secret')
    reopened = AgentService(instance['home'], token='secret')
    assert reopened.list_tasks(token='secret')[0]['task_id'] == task['task_id']
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'
    assert 'TEST TITLE' not in '\n'.join(p.read_text(encoding='utf-8') for p in Path(result['report']).iterdir() if p.is_file())


def test_real_second_desktop_start_enrolls_activation_and_lock(tmp_path):
    import os
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.managed_desktop import desktop_lock, consume_activation, signal_activation
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    with desktop_lock(instance['home']) as acquired:
        assert acquired
        for _ in range(2):
            process = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
                                      '--code', str(instance['code']), '--archive', str(instance['archive'])],
                                     env={**os.environ, 'HORIZON_DATA_HOME': str(instance['home'])},
                                     capture_output=True, timeout=10)
            assert process.returncode == 0, process.stderr
            assert consume_activation(instance['home'])
            assert not consume_activation(instance['home'])
        signal_activation(instance['home'])
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


@pytest.mark.parametrize('name', ['desktop.lock', 'desktop.activate'])
def test_real_desktop_refuses_replaced_lock_or_activation_without_writing(tmp_path, name):
    import os
    import subprocess
    import sys
    from contextlib import nullcontext
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.managed_desktop import desktop_lock, signal_activation, consume_activation
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    with desktop_lock(instance['home']):
        signal_activation(instance['home'])
    path = instance['home'] / name
    path.rename(path.with_name(name + '.retained'))
    path.write_text('USER FILE')
    with desktop_lock(instance['home']) if name == 'desktop.activate' else nullcontext():
        process = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
                                  '--code', str(instance['code']), '--archive', str(instance['archive'])],
                                 env={**os.environ, 'HORIZON_DATA_HOME': str(instance['home'])},
                                 capture_output=True, timeout=10)
        assert process.returncode == 2
        if name == 'desktop.activate':
            with pytest.raises(ValueError, match='identity'):
                consume_activation(instance['home'])
    assert path.read_text() == 'USER FILE'
    assert not (instance['home'] / 'diagnostics').exists()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert path.read_text() == 'USER FILE'


def test_activation_receipt_failure_releases_empty_file_and_can_retry(tmp_path, monkeypatch):
    import os
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.managed_desktop import signal_activation, consume_activation
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    def replace(source, target):
        if Path(target) == instance['registration']:
            raise OSError('receipt failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(replace, patch)
        with pytest.raises(ValueError, match='unavailable'):
            signal_activation(instance['home'])
    assert not (instance['home'] / 'desktop.activate').exists()
    signal_activation(instance['home'])
    assert consume_activation(instance['home'])
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_desktop_worker_streams_history_without_temporary_files(tmp_path):
    import json
    import queue
    import threading
    import uuid
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    from hostrun.desktop_worker import DesktopWorker
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            for delta, finish in [({'role': 'assistant', 'content': 'Ready'}, None), ({}, 'stop')]:
                row = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'test-model',
                       'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                self.wfile.write(('data: ' + json.dumps(row) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        def log_message(self, *args): pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
                  base_url=f'http://127.0.0.1:{server.server_port}/v1')
        app = DesktopWorker()
        app.home = instance['home']
        app.resolved = {'code': str(Path.cwd())}
        app.events = queue.Queue()
        app.cancelled = threading.Event()
        app.process = None
        session = str(uuid.uuid4())
        history = [{'role': 'You', 'text': 'Legacy violet moon'}, {'role': 'Horizon', 'text': 'Legacy response'}]
        for prompt in ('First question', 'Continue'):
            app.run_agent(prompt, session, history)
            events = []
            while not app.events.empty():
                events.append(app.events.get())
            assert any(kind == 'agent' and event.get('type') == 'final' for kind, event in events)
        assert json.dumps(requests[0]['messages']).count('Legacy violet moon') == 1
        assert json.dumps(requests[1]['messages']).count('Legacy violet moon') == 1
        assert 'First question' in json.dumps(requests[1]['messages'])
        assert not (instance['home'] / 'agent' / 'history').exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


@pytest.mark.parametrize('case', ['eof', 'malformed', 'invalid_session'])
def test_history_pipe_failure_exits_without_hanging_or_echoing_content(tmp_path, case):
    import os
    import subprocess
    import sys
    import uuid
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure, argv
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
              base_url='http://127.0.0.1:9/v1')
    args = argv(instance['home'], 'hello', kind='agent', code=Path.cwd())
    args += ['--history-stdin', '--session-id', 'invalid' if case == 'invalid_session' else str(uuid.uuid4())]
    content = '' if case == 'eof' else '{"type":"history","messages":"PRIVATE-HISTORY-MARKER"}\n'
    process = subprocess.run(args, input=content, env={**os.environ, 'HORIZON_PYTHON': sys.executable},
                             capture_output=True, text=True, encoding='utf-8', timeout=10)
    assert process.returncode != 0
    assert 'PRIVATE-HISTORY-MARKER' not in process.stdout + process.stderr
    assert 'SECRET' not in process.stdout + process.stderr
    assert 'Invalid session identity' in process.stdout if case == 'invalid_session' else 'Invalid conversation history' in process.stdout


def test_history_eof_rejects_later_delegate_without_pending_forever(tmp_path):
    import json
    import os
    import subprocess
    import sys
    import threading
    import uuid
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure, argv
    requests = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            if len(requests) == 1:
                delta = {'role': 'assistant', 'tool_calls': [{'index': 0, 'id': 'call', 'type': 'function',
                         'function': {'name': 'delegate', 'arguments': json.dumps({'role': 'development_reader', 'input': 'bounded'})}}]}
                finish = 'tool_calls'
            else:
                delta, finish = {'role': 'assistant', 'content': 'Owner unavailable'}, 'stop'
            for part, reason in [(delta, None), ({}, finish)]:
                row = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'test-model',
                       'choices': [{'index': 0, 'delta': part, 'finish_reason': reason}]}
                self.wfile.write(('data: ' + json.dumps(row) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        def log_message(self, *args): pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
                  base_url=f'http://127.0.0.1:{server.server_port}/v1')
        args = argv(instance['home'], 'hello', kind='agent', code=Path.cwd(), session_id=str(uuid.uuid4())) + ['--history-stdin']
        process = subprocess.run(args, input='{"type":"history","messages":[]}\n',
                                 env={**os.environ, 'HORIZON_PYTHON': sys.executable}, capture_output=True,
                                 text=True, encoding='utf-8', timeout=6)
        assert 'Delegation owner disconnected' in json.dumps(requests)
        assert 'SECRET' not in process.stdout + process.stderr
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_large_history_pipe_write_is_released_by_stop(tmp_path, monkeypatch):
    import queue
    import subprocess
    import threading
    import uuid
    from concurrent.futures import ThreadPoolExecutor
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure
    from hostrun.desktop_worker import DesktopWorker
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='test', api_key='SECRET')
    app = DesktopWorker()
    app.home = instance['home']
    app.resolved = {'code': str(Path.cwd())}
    app.events = queue.Queue()
    app.cancelled = threading.Event()
    app.process = None
    original = subprocess.Popen
    started = threading.Event()
    children = []
    def suspended(*args, **kwargs):
        # Real Windows process/pipe, deliberately not reading. This injects at
        # CreateProcess, not at the worker or model-service collaborator.
        create_suspended = 0x00000004
        kwargs['creationflags'] = kwargs.get('creationflags', 0) | create_suspended
        child = original(*args, **kwargs)
        children.append(child)
        started.set()
        return child
    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1) as pool:
        patch.setattr(subprocess, 'Popen', suspended)
        pending = pool.submit(app.run_agent, 'hello', str(uuid.uuid4()),
                              [{'role': 'You', 'text': 'PRIVATE-HISTORY-MARKER' * 200000}])
        try:
            assert started.wait(5)
            with pytest.raises(TimeoutError):
                pending.result(timeout=0.2)
        finally:
            app.stop()
        pending.result(timeout=5)
    assert children[0].poll() is not None
    assert not (instance['home'] / 'agent' / 'history').exists()
    while not app.events.empty():
        assert 'PRIVATE-HISTORY-MARKER' not in str(app.events.get())


@pytest.mark.parametrize('phase, expected', [('before_commit', 1), ('after_commit', 2)])
def test_managed_sqlite_real_transaction_crash_recovers_without_new_identity(tmp_path, phase, expected):
    import os
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    service = AgentService(instance['home'], token='s')
    service.create_task({'schema_version': 1, 'operation_id': 'original', 'title': 'original'}, token='s')
    paths = [instance['home'] / name for name in ('horizon.sqlite3', 'horizon.sqlite3-journal')]
    identities = [path.stat().st_ino for path in paths]
    script = '''
import os, sys
from hostrun.agent_service import AgentService
service = AgentService(sys.argv[1], token='s', transaction_observer=lambda phase: os._exit(71) if phase == sys.argv[2] else None)
service.create_task({'schema_version': 1, 'operation_id': 'interrupted', 'title': 'x' * (3 * 1024 * 1024)}, token='s')
'''
    child = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, str(instance['home']), phase],
                           env=os.environ.copy(), capture_output=True, timeout=15)
    assert child.returncode == 71, child.stderr
    from hostrun.desktop_upgrade import upgrade
    before_upgrade = [path.read_bytes() for path in paths]
    if phase == 'before_commit':
        refused = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'hot-report',
                                   confirmation=instance['instance_id'])
        assert refused['status'] == 'blocked'
        assert refused['reason'] == 'diagnostics_incomplete'
        assert [path.read_bytes() for path in paths] == before_upgrade
    upgrade_result = upgrade(instance['code'] / 'current', instance['home'], from_source='absent.zip', sha256='0' * 64)
    assert upgrade_result == {'status': 'blocked', 'reason': 'source_not_found'}
    assert [path.read_bytes() for path in paths] == before_upgrade
    reopened = AgentService(instance['home'], token='s')
    assert len(reopened.list_tasks(token='s')) == expected
    assert [path.stat().st_ino for path in paths] == identities
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


@pytest.mark.parametrize('name', ['horizon.sqlite3', 'horizon.sqlite3-journal', 'horizon.sqlite3-wal', 'horizon.sqlite3-shm'])
def test_managed_sqlite_rejects_replacements_and_unenrolled_sidecars(tmp_path, name):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    AgentService(instance['home'], token='s')
    path = instance['home'] / name
    if path.exists():
        path.rename(path.with_name(name + '.retained'))
    path.write_text('USER FILE')
    with pytest.raises(ValueError):
        AgentService(instance['home'], token='s')
    assert path.read_text() == 'USER FILE'
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == ('blocked' if name == 'horizon.sqlite3-journal' else 'partial')
    assert path.read_text() == 'USER FILE'


def test_agent_service_does_not_recreate_cleaned_home_while_cleanup_owns_lease(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance, lifecycle_lock
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report', confirmation=instance['instance_id'])
    with lifecycle_lock(tmp_path / (instance['instance_id'] + '.lock'), exclusive=True) as acquired:
        assert acquired
        with pytest.raises((ValueError, RuntimeError)):
            AgentService(instance['home'], token='s')
        assert not instance['home'].exists()


def test_managed_database_exception_rolls_back_and_releases_connection(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    def interrupt(phase):
        if phase == 'before_commit':
            raise RuntimeError('controlled transaction failure')
    service = AgentService(instance['home'], token='s', transaction_observer=interrupt)
    with pytest.raises(RuntimeError, match='controlled transaction'):
        service.create_task({'schema_version': 1, 'operation_id': 'failed', 'title': 'failed'}, token='s')
    reopened = AgentService(instance['home'], token='s')
    assert reopened.list_tasks(token='s') == []
    reopened.create_task({'schema_version': 1, 'operation_id': 'success', 'title': 'success'}, token='s')
    for name in ('horizon.sqlite3', 'horizon.sqlite3-journal'):
        path = instance['home'] / name
        path.rename(path.with_name(name + '.moved'))
        path.with_name(name + '.moved').rename(path)
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_managed_database_receipt_failure_retries_without_adopting_files(tmp_path, monkeypatch):
    import os
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    calls = 0
    def replace(source, target):
        nonlocal calls
        if Path(target) == instance['registration']:
            calls += 1
            if calls == 2:
                raise OSError('journal receipt failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(replace, patch)
        with pytest.raises(OSError, match='journal receipt failure'):
            AgentService(instance['home'], token='s')
    assert not (instance['home'] / 'horizon.sqlite3-journal').exists()
    assert (instance['home'] / 'horizon.sqlite3').stat().st_size == 0
    AgentService(instance['home'], token='s')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_busy_database_snapshot_blocks_cleanup_before_deletion(tmp_path):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.agent_service import AgentService
    entered, release = threading.Event(), threading.Event()
    def pause(phase):
        if phase == 'before_commit':
            entered.set()
            assert release.wait(30)
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    service = AgentService(instance['home'], token='s', transaction_observer=pause)
    with ThreadPoolExecutor(max_workers=1) as pool:
        task = pool.submit(service.create_task, {'schema_version': 1, 'operation_id': 'held', 'title': 'x' * (3 * 1024 * 1024)}, token='s')
        try:
            assert entered.wait(5)
            result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                      confirmation=instance['instance_id'])
            assert result['status'] == 'blocked'
            assert result['reason'] == 'diagnostics_incomplete'
            assert result['items'] == []
            assert result['postverification']['status'] == 'not_performed'
            assert result['process_evidence']['status'] == 'unknown'
            assert result['next_action'] == 'resolve_blockers'
            assert (instance['home'] / 'horizon.sqlite3').exists()
            assert (instance['home'] / 'horizon.sqlite3-journal').exists()
        finally:
            release.set()
        task.result(timeout=5)


def test_cleanup_failure_reports_files_already_removed(tmp_path):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text())['artifact']['sha256']
    install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    configure(instance['home'], provider='test', model='test', api_key='SECRET')
    model = instance['home'] / 'agent' / 'model.json'
    with model.open('rb'):
        result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                  confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert result['removed']
    assert all(name.startswith('app/current/') and not (instance['root'] / name).exists()
               for name in result['removed'])
    assert model.exists()


def test_layout_can_retry_after_directory_creation_failure(tmp_path, monkeypatch):
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    original = Path.stat
    def fail_data(path, *args, **kwargs):
        if path.name == 'data':
            raise OSError('controlled filesystem failure')
        return original(path, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'stat', fail_data)
        with pytest.raises(OSError):
            initialize_layout(tmp_path, instance['instance_id'])
    initialize_layout(tmp_path, instance['instance_id'])
    assert instance['home'].is_dir()


def test_layout_pins_root_before_enumeration(tmp_path, monkeypatch):
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    original = Path.iterdir
    attempts = []
    def swap_root(path):
        from hostrun.windows_cleanup import io_path
        if path == io_path(instance['root']) and not attempts:
            try:
                path.rename(tmp_path / 'moved-original')
            except OSError:
                attempts.append('blocked')
            else:
                attempts.append('replaced')
                path.mkdir()
        return original(path)
    monkeypatch.setattr(Path, 'iterdir', swap_root)
    initialize_layout(tmp_path, instance['instance_id'])
    assert attempts == ['blocked']


def test_layout_resumes_after_final_registration_write_fails(tmp_path, monkeypatch):
    from hostrun.cleanup import initialize_layout, preview
    instance = prepare_instance(tmp_path)
    writes = []
    def fail_final(source, target):
        if Path(target) == instance['registration']:
            writes.append(1)
            if len(writes) == 2:
                raise OSError('controlled final write failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(fail_final, patch)
        with pytest.raises(OSError):
            initialize_layout(tmp_path, instance['instance_id'])
    initialize_layout(tmp_path, instance['instance_id'])
    assert preview(tmp_path, instance['instance_id'])['owned_children'] == ['app', 'archive', 'data']
    assert instance['home'].is_dir()


def test_new_stage_and_child_are_pinned_before_identity_is_read(tmp_path, monkeypatch):
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    original = Path.stat
    attempts = []
    def race(path, *args, **kwargs):
        if path.name == 'app' and '.stage-' in path.parent.name and not attempts:
            for candidate in (path.parent, path):
                try:
                    candidate.rename(candidate.with_name(candidate.name + '-replaced'))
                except OSError:
                    attempts.append('blocked')
                else:
                    attempts.append('replaced')
        return original(path, *args, **kwargs)
    monkeypatch.setattr(Path, 'stat', race)
    initialize_layout(tmp_path, instance['instance_id'])
    assert attempts == ['blocked', 'blocked']


def test_resumed_layout_removes_its_empty_staging_directory(tmp_path, monkeypatch):
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    original = Path.stat
    def fail_mid_move(path, *args, **kwargs):
        if path.name == 'data' and '.stage-' in path.parent.name and (instance['code']).exists():
            raise OSError('controlled interrupted move')
        return original(path, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(Path, 'stat', fail_mid_move)
        with pytest.raises(OSError):
            initialize_layout(tmp_path, instance['instance_id'])
    initialize_layout(tmp_path, instance['instance_id'])
    assert not list(tmp_path.glob(instance['instance_id'] + '.stage-*'))


def test_clean_instance_can_be_cleaned_twice_and_initialized_again(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    for _ in range(2):
        result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                  confirmation=instance['instance_id'])
        assert result['status'] == 'cleaned'
        assert not instance['home'].exists()
    initialize_layout(tmp_path, instance['instance_id'])
    assert instance['home'].is_dir()


def test_keep_data_uninstall_preserves_session_and_reports_success(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    session = instance['home'] / 'horizon.sqlite3'
    session.write_bytes(b'original session')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'], mode='keep-data')
    assert result['status'] == 'uninstalled'
    assert session.read_bytes() == b'original session'
    assert not instance['code'].exists()


def test_installed_package_inventory_excludes_unknown_user_files(tmp_path):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, cleanup_instance
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text(encoding='utf-8'))['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    result = install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    assert result['status'] == 'ok'
    code = instance['code'] / 'current'
    assert (code / 'README.md').exists()
    unknown = code / 'personal.txt'
    unknown.write_text('original user document')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'], mode='keep-data')
    assert result['status'] == 'partial'
    assert not (code / 'README.md').exists()
    assert unknown.read_text() == 'original user document'


def test_package_uninstall_removes_registered_empty_directory_skeleton(tmp_path):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, cleanup_instance
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text())['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'], mode='keep-data')
    assert result['status'] == 'uninstalled'
    assert not instance['code'].exists()


@pytest.mark.parametrize('replacement', ['# fixture horizon\n', 'USER REPLACEMENT'])
def test_package_inventory_commit_failure_preserves_unproven_files(tmp_path, monkeypatch, replacement):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text())['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    def fail_inventory(source, target):
        if Path(target) == instance['registration'] and (instance['code'] / 'current/.horizon/dist.lock.json').exists() and (instance['code'] / 'current/.horizon/dist.lock.json').stat().st_size:
            raise OSError('controlled inventory commit failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(fail_inventory, patch)
        with pytest.raises(OSError):
            install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    installed = instance['code'] / 'current' / 'README.md'
    installed.rename(installed.with_name('original-readme.md'))
    installed.write_text(replacement)
    original_id = installed.stat().st_ino
    result = install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    assert result['status'] == 'blocked'
    assert installed.read_text() == replacement
    assert installed.stat().st_ino == original_id


def test_package_install_refuses_current_junction_inserted_after_absence_check(tmp_path, monkeypatch):
    import json
    import _winapi
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text())['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    external = tmp_path.parent / 'external'
    external.mkdir()
    original = Path.exists
    inserted = []
    def race(path):
        present = original(path)
        from hostrun.windows_cleanup import io_path
        if path == io_path(code) and not present and not inserted:
            _winapi.CreateJunction(str(external), str(code))
            inserted.append(True)
        return present
    monkeypatch.setattr(Path, 'exists', race)
    with pytest.raises((OSError, ValueError)):
        install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    assert inserted == [True]
    assert not list(external.iterdir())


def test_initial_install_journal_failure_leaves_no_unowned_current(tmp_path, monkeypatch):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package
    package = _build(tmp_path.parent / 'fixture')
    digest = json.loads(Path(package['digest']).read_text())['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    def fail_journal(source, target):
        if Path(target) == instance['registration']:
            raise OSError('controlled journal failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(fail_journal, patch)
        with pytest.raises(OSError):
            install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    assert not (instance['code'] / 'current').exists()
    assert install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)['status'] == 'ok'


def test_legacy_install_journal_preserves_unproven_replacement(tmp_path):
    from test_dist_install import _build
    from hostrun import cleanup, dist
    package = _build(tmp_path.parent / 'fixture')
    digest = package['artifact']['sha256']
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    code.mkdir()
    stat = code.stat()
    # Fixture produced by the previous two-field protocol, without an inventory.
    record = cleanup._read_registration(instance['registration'])
    record['installation'] = {'digest': digest, 'identity': [stat.st_dev, stat.st_ino]}
    cleanup._write_registration(instance['registration'], record)
    assert dist.install_package(code, from_source=package['artifact']['path'], sha256=digest)['status'] == 'ok'
    (code / 'common.py').rename(code / 'original-partial.py')
    (code / 'common.py').write_text('USER REPLACEMENT MUST SURVIVE')
    before = instance['registration'].read_bytes()
    result = cleanup.install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], digest)
    assert result == {'status': 'blocked', 'reason': 'interrupted_inventory_unavailable'}
    assert instance['registration'].read_bytes() == before
    assert (code / 'common.py').read_text() == 'USER REPLACEMENT MUST SURVIVE'
    result = cleanup.cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports', confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert (code / 'common.py').read_text() == 'USER REPLACEMENT MUST SURVIVE'



@pytest.mark.parametrize('report_failure', [False, True])
def test_cleanup_stops_exact_job_owner_and_preserves_unrelated_process(tmp_path, report_failure):
    import os
    import subprocess
    import sys
    import time
    from hostrun.cleanup import initialize_layout, cleanup_instance
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    ready = tmp_path.parent / 'owner-ready'
    script = (
        'import subprocess,sys,time; from pathlib import Path; '
        'from hostrun.desktop_processes import install; '
        'from hostrun.cleanup import register_instance_owner, instance_lock; '
        'install(); lease=instance_lock(Path(sys.argv[1])); lease.__enter__(); '
        'register_instance_owner(Path(sys.argv[1])); '
        'child=subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)"]); '
        'Path(sys.argv[2]).write_text(str(child.pid)); time.sleep(60)'
    )
    owner = subprocess.Popen([sys.executable, '-X', 'utf8', '-c', script, str(instance['home']), str(ready)],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=os.environ.copy())
    sentinel = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
    try:
        deadline = time.monotonic() + 5
        while not ready.exists() and owner.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.exists(), owner.communicate(timeout=2)
        if report_failure:
            output = tmp_path.parent / 'report'
            output.write_text('not a directory')
            with pytest.raises(OSError):
                cleanup_instance(tmp_path, instance['instance_id'], output, confirmation=instance['instance_id'])
            assert owner.poll() is None
            assert sentinel.poll() is None
            return
        result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                  confirmation=instance['instance_id'])
        assert owner.wait(timeout=5) is not None
        assert sentinel.poll() is None
        assert result['status'] == 'cleaned'
        assert (Path(result['report']) / 'summary.md').is_file()
        assert result['processes']['status'] == 'stopped'
        assert result['processes']['observed_processes'] >= 2
        assert result['process_evidence']['status'] == 'verified'
        assert result['process_evidence']['scope'] == 'registered_job_and_observed_process_snapshot'
        assert result['postverification']['status'] == 'verified'
        assert result['next_action'] == 'prepare_reinstall'
        import ctypes
        from ctypes import wintypes as w
        api = ctypes.WinDLL('kernel32', use_last_error=True)
        api.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        api.OpenProcess.restype = w.HANDLE
        api.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
        api.CloseHandle.argtypes = [w.HANDLE]
        child = api.OpenProcess(0x100000, False, int(ready.read_text()))
        if child:
            try:
                assert api.WaitForSingleObject(child, 0) == 0
            finally:
                api.CloseHandle(child)
        else:
            assert ctypes.get_last_error() == 87
    finally:
        for process in (owner, sentinel):
            if process.poll() is None:
                process.kill()
            process.wait(timeout=5)


def test_real_model_configuration_is_owned_and_removed_without_secret_report(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='test-model', api_key='SECRET-CONFIG-MARKER')
    config = instance['home'] / 'agent' / 'model.json'
    assert config.exists()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'
    assert not config.exists()
    report_text = '\n'.join(p.read_text(encoding='utf-8') for p in Path(result['report']).iterdir() if p.is_file())
    assert 'SECRET-CONFIG-MARKER' not in report_text


def test_model_cleanup_preserves_replaced_file_and_unknown_neighbor(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='test-model', api_key='SECRET')
    folder = instance['home'] / 'agent'
    config = folder / 'model.json'
    config.rename(folder / 'user-retained-original.json')
    config.write_text('USER REPLACEMENT')
    neighbor = folder / 'personal.txt'
    neighbor.write_text('USER DOCUMENT')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'partial'
    assert config.read_text() == 'USER REPLACEMENT'
    assert neighbor.read_text() == 'USER DOCUMENT'


def test_model_reconfiguration_keeps_registered_identity(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    for key in ('FIRST SECRET', 'SECOND SECRET'):
        configure(instance['home'], provider='test', model='test-model', api_key=key)
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_model_update_write_failure_preserves_previous_configuration(tmp_path, monkeypatch):
    import ctypes
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='ORIGINAL SECRET')
    config = instance['home'] / 'agent' / 'model.json'
    before = config.read_bytes()
    original_dll = ctypes.WinDLL
    kernel = original_dll('kernel32', use_last_error=True)
    def partial_write(handle, buffer, size, written, overlap):
        kernel.WriteFile.argtypes = partial_write.argtypes
        if is_registration_write(kernel, handle):
            return kernel.WriteFile(handle, buffer, size, written, overlap)
        kernel.WriteFile(handle, buffer, min(size, 55), written, overlap)
        ctypes.set_last_error(112)
        return 0
    class KernelProxy:
        def __getattr__(self, name):
            return partial_write if name == 'WriteFile' else getattr(kernel, name)
    def dll(name, *args, **kwargs):
        return KernelProxy() if name == 'kernel32' else original_dll(name, *args, **kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(ctypes, 'WinDLL', dll)
        with pytest.raises(OSError):
            configure(instance['home'], provider='test', model='second', api_key='NEW SECRET')
    assert config.read_bytes() == before


def test_model_public_save_recovers_published_config_after_receipt_failure(tmp_path, monkeypatch):
    import os
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='SECRET')
    writes = 0
    def replace(source, target):
        nonlocal writes
        if Path(target) == instance['registration']:
            writes += 1
            if writes == 2:
                raise OSError('injected final receipt failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(replace, patch)
        with pytest.raises(OSError):
            configure(instance['home'], provider='test', model='second', api_key='SECRET')
    configure(instance['home'], provider='test', model='third', api_key='SECRET')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_model_runtime_waits_for_configuration_publication(tmp_path, monkeypatch):
    import ctypes
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure, runtime
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='SECRET')
    original_dll = ctypes.WinDLL
    kernel = original_dll('kernel32', use_last_error=True)
    moved = threading.Event()
    release = threading.Event()
    def set_info(handle, kind, buffer, size):
        kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
        result = kernel.SetFileInformationByHandle(handle, kind, buffer, size)
        if kind == 3 and result and not moved.is_set():
            moved.set()
            assert release.wait(5)
        return result
    class KernelProxy:
        def __init__(self):
            self.api = original_dll('kernel32', use_last_error=True)
        def __getattr__(self, name):
            return set_info if name == 'SetFileInformationByHandle' else getattr(self.api, name)
    def dll(name, *args, **kwargs):
        return KernelProxy() if name == 'kernel32' else original_dll(name, *args, **kwargs)
    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=2) as pool:
        patch.setattr(ctypes, 'WinDLL', dll)
        writer = pool.submit(configure, instance['home'], provider='test', model='second', api_key='SECRET')
        assert moved.wait(5)
        reader = pool.submit(runtime, instance['home'])
        try:
            with pytest.raises(TimeoutError):
                reader.result(timeout=0.15)
        finally:
            release.set()
        writer.result(timeout=5)
        assert reader.result(timeout=5)['model'] == 'second'


def test_configure_cleanup_reinitialize_configure_round_trip(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    for _ in range(2):
        initialize_layout(tmp_path, instance['instance_id'])
        configure(instance['home'], provider='test', model='test', api_key='SECRET')
        result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                  confirmation=instance['instance_id'])
        assert result['status'] == 'cleaned'


def test_gui_model_discovery_selection_refresh_are_owned(tmp_path):
    import json
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun import embedded_agent
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({'data': [{'id': 'chat-a'}, {'id': 'chat-b'}]}).encode())
        def log_message(self, *args):
            pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        embedded_agent.discover_and_configure(instance['home'], provider='custom', api_key='SECRET',
                                             base_url=f'http://127.0.0.1:{server.server_port}/v1')
        embedded_agent.select_model(instance['home'], 'chat-b')
        embedded_agent.refresh_models(instance['home'])
        assert embedded_agent.runtime(instance['home'])['model'] == 'chat-b'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


@pytest.mark.parametrize('crash_at, expected', [('written', 'first'), ('backup', 'first'), ('published', 'second')])
def test_model_runtime_recovers_real_process_interruption(tmp_path, crash_at, expected):
    import os
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.embedded_agent import configure, runtime
    from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
    from hostrun.cleanup import InstanceInvalid
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='SECRET')
    snapshot = backup_owned_data(instance['home'])
    script = '''
import ctypes, os, sys
from pathlib import Path
sys.path.insert(0,str(Path.cwd()/'tests'))
from native_registration import is_registration_write
from hostrun.embedded_agent import configure
original = ctypes.WinDLL
kernel = original('kernel32', use_last_error=True)
count = 0
def set_info(handle, kind, buffer, size):
    global count
    kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
    result = kernel.SetFileInformationByHandle(handle, kind, buffer, size)
    if kind == 3 and result:
        count += 1
        if (sys.argv[2] == 'backup' and count == 1) or (sys.argv[2] == 'published' and count == 2):
            os._exit(74)
    return result
def flush(handle):
    kernel.FlushFileBuffers.argtypes = flush.argtypes
    result = kernel.FlushFileBuffers(handle)
    if result and sys.argv[2] == 'written' and not is_registration_write(kernel, handle): os._exit(74)
    return result
class Proxy:
    def __getattr__(self, name):
        if name == 'SetFileInformationByHandle': return set_info
        if name == 'FlushFileBuffers': return flush
        return getattr(kernel, name)
ctypes.WinDLL = lambda name, *args, **kwargs: Proxy() if name == 'kernel32' else original(name, *args, **kwargs)
configure(Path(sys.argv[1]), provider='test', model='second', api_key='SECRET')
'''
    process = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, str(instance['home']), crash_at],
                             env=os.environ.copy(), capture_output=True, timeout=10)
    assert process.returncode == 74, process.stderr
    before = {path: path.read_bytes() for path in (instance['home'] / 'agent').iterdir() if path.is_file()}
    with pytest.raises(InstanceInvalid):
        restore_owned_data(instance['home'], snapshot['snapshot_id'])
    assert {path: path.read_bytes() for path in (instance['home'] / 'agent').iterdir() if path.is_file()} == before
    assert runtime(instance['home'])['model'] == expected
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_node_agent_rejects_replaced_managed_credentials(tmp_path):
    import os
    import shutil
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='SECRET')
    config = instance['home'] / 'agent' / 'model.json'
    config.rename(config.with_suffix('.retained'))
    config.write_text('{"provider":"test","model":"first","apiKey":"REPLACED"}')
    process = subprocess.run([shutil.which('node'), 'harness/base/dist/main.js', '--home', str(instance['home']),
                              '--task', 'hello', '--kind', 'intent_judgement'],
                             env={**os.environ, 'HORIZON_PYTHON': sys.executable}, capture_output=True,
                             text=True, encoding='utf-8', timeout=15)
    assert process.returncode != 0
    assert 'Model configuration identity validation failed' in process.stdout + process.stderr
    assert not (instance['home'] / 'agent' / 'pi').exists()


def test_managed_node_does_not_duplicate_credentials_in_pi_auth(tmp_path):
    import os
    import shutil
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='SECRET')
    process = subprocess.run([shutil.which('node'), 'harness/base/dist/main.js', '--home', str(instance['home']),
                              '--task', 'hello', '--kind', 'intent_judgement'],
                             env={**os.environ, 'HORIZON_PYTHON': sys.executable}, capture_output=True,
                             text=True, encoding='utf-8', timeout=15)
    assert 'Unknown model' in process.stdout
    assert not (instance['home'] / 'agent' / 'pi' / 'auth.json').exists()
    assert 'SECRET' not in process.stdout + process.stderr


@pytest.mark.parametrize('residue', ['none', 'replacement', 'unknown'])
def test_managed_pi_session_resumes_and_cleanup_removes_only_owned_files(tmp_path, residue):
    import json
    import os
    import subprocess
    import sys
    import threading
    import uuid
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun import embedded_agent
    requests = []
    protected = []
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            requests.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
            path = instance['home'] / 'agent' / 'pi' / 'sessions' / session / 'session.jsonl'
            try:
                path.rename(path.with_suffix('.moved'))
            except PermissionError:
                protected.append(True)
            else:
                protected.append(False)
                path.with_suffix('.moved').rename(path)
            self.send_response(200)
            self.send_header('Content-Type', 'text/event-stream')
            self.end_headers()
            for delta, finish in [({'role': 'assistant', 'content': 'Ready'}, None), ({}, 'stop')]:
                chunk = {'id': 'test', 'object': 'chat.completion.chunk', 'created': 1, 'model': 'test-model',
                         'choices': [{'index': 0, 'delta': delta, 'finish_reason': finish}]}
                self.wfile.write(('data: ' + json.dumps(chunk) + '\n\n').encode())
            self.wfile.write(b'data: [DONE]\n\n')
        def log_message(self, *args): pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        embedded_agent.configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
                                 base_url=f'http://127.0.0.1:{server.server_port}/v1')
        session = str(uuid.uuid4())
        for prompt in ('First unique question', 'Continue'):
            args = embedded_agent.argv(instance['home'], prompt, kind='intent_judgement', code=Path.cwd(), session_id=session)
            process = subprocess.run(args, env={**os.environ, 'HORIZON_PYTHON': sys.executable},
                                     capture_output=True, text=True, encoding='utf-8', timeout=20)
            assert process.returncode == 0, process.stdout + process.stderr
            assert 'SECRET' not in process.stdout + process.stderr
        assert 'First unique question' in json.dumps(requests[-1])
        assert protected == [True, True]
        if residue == 'none':
            from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
            session_path = instance['home'] / 'agent/pi/sessions' / session / 'session.jsonl'
            before = session_path.read_bytes()
            snapshot = backup_owned_data(instance['home'])
            args = embedded_agent.argv(instance['home'], 'After snapshot', kind='intent_judgement', code=Path.cwd(), session_id=session)
            process = subprocess.run(args, env={**os.environ, 'HORIZON_PYTHON': sys.executable},
                                     capture_output=True, text=True, encoding='utf-8', timeout=20)
            assert process.returncode == 0, process.stdout + process.stderr
            assert session_path.read_bytes() != before
            assert restore_owned_data(instance['home'], snapshot['snapshot_id'])['status'] == 'restored'
            assert session_path.read_bytes() == before
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
    session_path = instance['home'] / 'agent' / 'pi' / 'sessions' / session / 'session.jsonl'
    if residue == 'replacement':
        session_path.rename(session_path.with_suffix('.retained'))
        session_path.write_text('USER REPLACEMENT')
    elif residue == 'unknown':
        session_path.with_name('personal.txt').write_text('USER DOCUMENT')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == ('cleaned' if residue == 'none' else 'partial')
    if residue == 'replacement':
        assert session_path.read_text() == 'USER REPLACEMENT'
    elif residue == 'unknown':
        assert session_path.with_name('personal.txt').read_text() == 'USER DOCUMENT'


def test_gui_refresh_cannot_overwrite_new_credentials(tmp_path):
    import json
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout
    from hostrun import embedded_agent
    entered, release = threading.Event(), threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            entered.set()
            assert release.wait(5)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({'data': [{'id': 'old-model'}]}).encode())
        def log_message(self, *args): pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    embedded_agent.configure(instance['home'], provider='custom', model='old-model', api_key='OLD',
                             base_url=f'http://127.0.0.1:{server.server_port}/v1')
    try:
        with ThreadPoolExecutor(max_workers=1) as pool:
            refresh = pool.submit(embedded_agent.refresh_models, instance['home'])
            try:
                assert entered.wait(5)
                embedded_agent.configure(instance['home'], provider='new-provider', model='new-model', api_key='NEW')
            finally:
                release.set()
            with pytest.raises(ValueError, match='configuration changed'):
                refresh.result(timeout=5)
        assert embedded_agent.runtime(instance['home'])['provider'] == 'new-provider'
    finally:
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('written', [0, 12])
def test_pi_interrupted_header_stays_blocked_without_identity_drift(tmp_path, written):
    import os
    import subprocess
    import sys
    import uuid
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun import embedded_agent
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    embedded_agent.configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
                             base_url='http://127.0.0.1:9/v1')
    injection = tmp_path.parent / 'injection'
    injection.mkdir()
    (injection / 'sitecustomize.py').write_text('''
import ctypes, os, sys
sys.path.insert(0,os.path.join(os.getcwd(),'tests'))
from native_registration import is_registration_write
original = ctypes.WinDLL
kernel = original('kernel32', use_last_error=True)
def write(handle, buffer, size, written, overlap):
    kernel.WriteFile.argtypes = write.argtypes
    if is_registration_write(kernel, handle):
        return kernel.WriteFile(handle, buffer, size, written, overlap)
    kernel.WriteFile(handle, buffer, int(os.environ['HEADER_BYTES']), written, overlap)
    os._exit(75)
class Proxy:
    def __getattr__(self, name):
        return write if name == 'WriteFile' else getattr(kernel, name)
ctypes.WinDLL = lambda name, *args, **kwargs: Proxy() if name == 'kernel32' else original(name, *args, **kwargs)
''')
    session = str(uuid.uuid4())
    args = embedded_agent.argv(instance['home'], 'hello', kind='intent_judgement', code=Path.cwd(), session_id=session)
    environment = {**os.environ, 'HORIZON_PYTHON': sys.executable}
    failed = subprocess.run(args, env={**environment, 'PYTHONPATH': str(injection), 'HEADER_BYTES': str(written)},
                            capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert failed.returncode != 0
    path = instance['home'] / 'agent' / 'pi' / 'sessions' / session / 'session.jsonl'
    before = path.read_bytes()
    assert len(before) == written
    identity = path.stat().st_ino
    retry = subprocess.run(args, env=environment, capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert retry.returncode != 0
    assert 'Managed Pi session unavailable' in retry.stdout
    assert path.read_bytes() == before
    assert path.stat().st_ino == identity
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                              confirmation=instance['instance_id'])
    assert result['status'] == 'cleaned'


def test_killed_node_releases_pi_guardian_without_polling_process(tmp_path):
    import os
    import subprocess
    import sys
    import threading
    import time
    import uuid
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun import embedded_agent
    entered, release = threading.Event(), threading.Event()
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            entered.set()
            release.wait(10)
        def log_message(self, *args): pass
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    process = None
    try:
        embedded_agent.configure(instance['home'], provider='horizon-test', model='test-model', api_key='SECRET',
                                 base_url=f'http://127.0.0.1:{server.server_port}/v1')
        session = str(uuid.uuid4())
        args = embedded_agent.argv(instance['home'], 'hello', kind='intent_judgement', code=Path.cwd(), session_id=session)
        process = subprocess.Popen(args, env={**os.environ, 'HORIZON_PYTHON': sys.executable},
                                   stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        assert entered.wait(10)
        path = instance['home'] / 'agent' / 'pi' / 'sessions' / session / 'session.jsonl'
        with pytest.raises(PermissionError):
            path.rename(path.with_suffix('.moved'))
        process.kill()
        process.communicate(timeout=5)
        deadline = time.monotonic() + 5
        while True:
            try:
                path.rename(path.with_suffix('.moved'))
                path.with_suffix('.moved').rename(path)
                break
            except PermissionError:
                assert time.monotonic() < deadline, 'guardian retained file after Node exit'
                time.sleep(0.02)
        result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                                  confirmation=instance['instance_id'])
        assert result['status'] == 'cleaned'
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.communicate(timeout=5)
        release.set()
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('damage', ['missing', 'tampered', 'lock_directory', 'junction'])
def test_invalid_instance_real_desktop_never_writes_home(tmp_path, damage):
    import os
    import subprocess
    import sys
    instance = prepare_instance(tmp_path)
    if damage == 'missing':
        instance['registration'].unlink()
    elif damage == 'tampered':
        instance['registration'].write_text('{}')
    elif damage == 'lock_directory':
        (tmp_path / (instance['instance_id'] + '.lock')).mkdir()
    else:
        import _winapi
        external = tmp_path.parent / 'external'
        external.mkdir()
        _winapi.CreateJunction(str(external), str(instance['home']))
    result = subprocess.run(
        [sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
         '--code', str(instance['code']), '--archive', str(instance['archive'])],
        env={**os.environ, 'HORIZON_DATA_HOME': str(instance['home'])},
        capture_output=True, timeout=3)
    assert result.returncode != 0
    if damage == 'junction':
        assert not list(external.iterdir())
    else:
        assert not instance['home'].exists()


@pytest.mark.parametrize('mode', ['managed', 'report_unavailable', 'ordinary'])
def test_managed_real_desktop_failure_exports_category_without_raw_traceback(tmp_path, mode):
    import os
    import shutil
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    home = instance['home'] if mode != 'ordinary' else tmp_path.parent / 'ordinary'
    if mode == 'report_unavailable':
        import _winapi
        external = tmp_path.parent / 'external-report'
        external.mkdir()
        _winapi.CreateJunction(str(external), str(tmp_path.parent / 'test-reports'))
    source = Path(__file__).resolve().parents[1]
    tool = tmp_path.parent / 'tool'
    shutil.copytree(source / 'hostrun', tool / 'hostrun', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(source / 'common.py', tool / 'common.py')
    # Only replace the OS dialog boundary so a real -m failure can finish unattended.
    (tool / 'sitecustomize.py').write_text(
        'import ctypes\nctypes.windll.user32.MessageBoxW = lambda owner, message, title, flags: print(message) or 1\n',
        encoding='utf-8')
    code = instance['code'] if mode == 'ordinary' else instance['code'] / 'current'
    result = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
                             '--code', str(code), '--archive', str(instance['archive'])],
                            cwd=tool, env={**os.environ, 'PYTHONPATH': os.pathsep.join((str(tool), str(source))),
                                           'HORIZON_DATA_HOME': str(home)},
                            capture_output=True, text=True, encoding='utf-8', timeout=10)
    if mode == 'ordinary':
        assert result.returncode == 1
        assert 'Traceback' in (tool / '.horizon/desktop-error.log').read_text(encoding='utf-8')
        return
    assert result.returncode == 2
    assert 'OSError' in result.stdout
    assert 'Traceback' not in result.stdout + result.stderr
    assert not (tool / '.horizon/desktop-error.log').exists()
    if mode == 'report_unavailable':
        assert '诊断导出未完成' in result.stdout
        assert not list(external.iterdir())
        return
    reports = list((tmp_path.parent / 'test-reports' / instance['instance_id']).glob('horizon-report-*'))
    assert len(reports) == 1
    assert str(reports[0]) in result.stdout
    events = (reports[0] / 'events.jsonl').read_text(encoding='utf-8')
    assert 'OSError' in events


@pytest.mark.parametrize('managed,connected', [(True, True), (False, True), (True, False)])
def test_managed_renderer_raw_stderr_is_not_persisted_and_exit_is_reported(tmp_path, managed, connected):
    import json
    import os
    import shutil
    import subprocess
    import sys
    from hostrun.cleanup import initialize_layout
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    home = instance['home'] if managed else tmp_path.parent / 'ordinary'
    source = Path(__file__).resolve().parents[1]
    tool = tmp_path.parent / 'tool'
    shutil.copytree(source / 'hostrun', tool / 'hostrun', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(source / 'common.py', tool / 'common.py')
    (tool / 'sitecustomize.py').write_text(
        'import ctypes\nctypes.windll.user32.MessageBoxW = lambda *args: 1\n', encoding='utf-8')
    code = instance['code'] / 'current' if managed else instance['code']
    renderer_source = tmp_path.parent / 'renderer-source' if managed else code
    desktop = renderer_source / 'electron'
    runtime = desktop / 'node_modules/electron/dist'
    runtime.mkdir(parents=True)
    shutil.copyfile(shutil.which('node'), runtime / 'electron.exe')
    (desktop / 'package.json').write_text(json.dumps({'main': 'actor.cjs'}))
    marker = 'SYNTHETIC-RENDERER-SECRET-DO-NOT-LOG'
    (desktop / 'actor.cjs').write_text('''
const fs = require('fs');
const net = require('net');
const secret = 'SYNTHETIC-RENDERER-SECRET-DO-NOT-LOG';
process.stderr.write(secret);
if (process.env.ELECTRON_LOG_FILE) fs.writeFileSync(process.env.ELECTRON_LOG_FILE, secret);
if (process.env.TEST_RENDERER_EARLY_EXIT === '1') process.exit(17);
const socket = net.connect(Number(process.env.HORIZON_DESKTOP_PORT), '127.0.0.1', () => {
  socket.write(process.env.HORIZON_DESKTOP_TOKEN + '\\n');
});
socket.once('data', () => process.exit(17));
setTimeout(() => process.exit(18), 8000);
''', encoding='utf-8')
    if managed:
        from hostrun.cleanup import install_test_package
        from hostrun.distribution import build
        from test_dist_install import PACKAGE_FILES, _host_compat, _write_tree

        _write_tree(renderer_source, PACKAGE_FILES)
        package = build(source=renderer_source, out=tmp_path.parent / 'renderer-package',
                        version='0.1.0', channel='stable', commit='test', compat=_host_compat())
        assert install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'],
                                    package['artifact']['sha256'])['status'] == 'ok'
    result = subprocess.run([sys.executable, '-X', 'utf8', '-m', 'hostrun.desktop',
                             '--code', str(code), '--archive', str(instance['archive'])],
                            cwd=tool, env={**os.environ, 'PYTHONPATH': os.pathsep.join((str(tool), str(source))),
                                           'HORIZON_DATA_HOME': str(home),
                                           'ELECTRON_LOG_FILE': str(tmp_path.parent / 'inherited.log'),
                                           'ELECTRON_ENABLE_LOGGING': '1',
                                           'TEST_RENDERER_EARLY_EXIT': '0' if connected else '1'},
                            capture_output=True, text=True, encoding='utf-8', timeout=20)
    if not managed:
        assert result.returncode == 1
        assert marker in (home / 'desktop-electron.log').read_text(encoding='utf-8')
        return
    assert result.returncode == 2, result.stderr
    assert not (instance['home'] / 'desktop-electron.log').exists()
    assert marker not in result.stdout + result.stderr
    report = next((tmp_path.parent / 'test-reports' / instance['instance_id']).glob('horizon-report-*'))
    events = [json.loads(line) for line in (report / 'events.jsonl').read_text().splitlines()]
    category = 'renderer_exit' if connected else 'renderer_start_failed'
    assert any(event.get('code') == category and event.get('exit_code') == 17 for event in events)
    assert all(marker not in path.read_text(encoding='utf-8') for path in report.iterdir() if path.is_file())


def test_experimental_code_transaction_preserves_home_and_cleans_enrolled_backups(tmp_path):
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, cleanup_instance
    from hostrun.managed_upgrade import stage_code_transaction, rollback_code_transaction
    from hostrun.embedded_agent import configure, load_model_config
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first', version='0.1.0')
    second = _build(tmp_path.parent / 'second', version='0.2.0')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    configure(instance['home'], provider='openai', api_key='synthetic-upgrade-key', model='gpt-4o')
    service = AgentService(instance['home'], token='test')
    task = service.create_task({'schema_version': 1, 'operation_id': 'create', 'title': 'kept'}, token='test')
    code = instance['code'] / 'current'
    previous_id = (code / 'README.md').stat().st_ino
    result = stage_code_transaction(code, instance['home'], from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    assert result['status'] == 'ok', result
    assert json.loads((code / 'manifest.json').read_text())['version'] == '0.2.0'
    assert load_model_config(instance['home'])['apiKey'] == 'synthetic-upgrade-key'
    assert AgentService(instance['home'], token='test').list_tasks(token='test')[0]['task_id'] == task['task_id']
    assert result['data_migration'] == 'not_performed'
    assert rollback_code_transaction(code, instance['home'], result['transaction_id'])['status'] == 'restored'
    assert json.loads((code / 'manifest.json').read_text())['version'] == '0.1.0'
    assert (code / 'README.md').stat().st_ino == previous_id
    assert rollback_code_transaction(code, instance['home'], result['transaction_id'])['status'] == 'restored'
    assert cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                            confirmation=instance['instance_id'])['status'] == 'cleaned'


def test_startup_rechecks_pending_upgrade_after_acquiring_lease(tmp_path, monkeypatch):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.managed_upgrade import stage_code_transaction
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    second = _build(tmp_path.parent / 'second', version='0.2.0')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    entered, resume = threading.Event(), threading.Event()
    original = Path.open
    def open_file(path, *args, **kwargs):
        if path.name == instance['instance_id'] + '.gate' and threading.current_thread().name.startswith('startup') and not entered.is_set():
            entered.set()
            assert resume.wait(10)
        return original(path, *args, **kwargs)
    with monkeypatch.context() as patch, ThreadPoolExecutor(max_workers=1, thread_name_prefix='startup') as pool:
        patch.setattr(Path, 'open', open_file)
        future = pool.submit(AgentService, instance['home'], token='test')
        assert entered.wait(5)
        try:
            # An actual no-delete-sharing file handle interrupts publishing.
            with (instance['code'] / 'current/README.md').open('rb'):
                with pytest.raises(PermissionError):
                    stage_code_transaction(instance['code'] / 'current', instance['home'],
                        from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
        finally:
            resume.set()
        with pytest.raises(InstanceInvalid):
            future.result(timeout=5)
    from hostrun.cleanup import cleanup_instance
    assert cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report',
                            confirmation=instance['instance_id'])['status'] == 'cleaned'
    initialize_layout(tmp_path, instance['instance_id'])
    assert AgentService(instance['home'], token='test').list_tasks(token='test') == []


def test_internal_upgrade_data_snapshot_restores_real_database_and_credentials(tmp_path):
    from hostrun.cleanup import initialize_layout, cleanup_instance
    from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
    from hostrun.embedded_agent import configure, load_model_config
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    home = instance['home']
    configure(home, provider='openai', model='test', api_key='before-upgrade')
    service = AgentService(home, token='test')
    original = service.create_task({'schema_version': 1, 'operation_id': 'first', 'title': 'before'}, token='test')
    snapshot = backup_owned_data(home)
    assert snapshot['status'] == 'backed_up'
    configure(home, provider='openai', model='changed', api_key='after-upgrade')
    service.create_task({'schema_version': 1, 'operation_id': 'second', 'title': 'after'}, token='test')
    assert restore_owned_data(home, snapshot['snapshot_id'])['status'] == 'restored'
    assert load_model_config(home)['apiKey'] == 'before-upgrade'
    assert [task['task_id'] for task in AgentService(home, token='test').list_tasks(token='test')] == [original['task_id']]
    assert cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports',
                            confirmation=instance['instance_id'])['status'] == 'cleaned'


def test_data_restore_partial_write_blocks_startup_and_retries_from_snapshot(tmp_path, monkeypatch):
    import ctypes
    from hostrun.cleanup import initialize_layout, InstanceInvalid
    from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
    from hostrun.embedded_agent import configure, load_model_config
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='before')
    snapshot = backup_owned_data(instance['home'])
    configure(instance['home'], provider='test', model='second', api_key='after')
    original = ctypes.WinDLL
    kernel = original('kernel32', use_last_error=True)
    def partial_write(handle, buffer, size, written, overlap):
        kernel.WriteFile.argtypes = partial_write.argtypes
        if is_registration_write(kernel, handle):
            return kernel.WriteFile(handle, buffer, size, written, overlap)
        kernel.WriteFile(handle, buffer, min(size, 7), written, overlap)
        ctypes.set_last_error(112)
        return 0
    class Proxy:
        def __getattr__(self, name):
            return partial_write if name == 'WriteFile' else getattr(kernel, name)
    with monkeypatch.context() as patch:
        patch.setattr(ctypes, 'WinDLL', lambda name, *a, **kw: Proxy() if name == 'kernel32' else original(name, *a, **kw))
        with pytest.raises(OSError):
            restore_owned_data(instance['home'], snapshot['snapshot_id'])
    with pytest.raises(InstanceInvalid):
        load_model_config(instance['home'])
    assert restore_owned_data(instance['home'], snapshot['snapshot_id'])['status'] == 'restored'
    assert load_model_config(instance['home'])['apiKey'] == 'before'


@pytest.mark.parametrize('target', ['original', 'backup', 'backup_content'])
def test_data_restore_preserves_foreign_or_changed_snapshot_files(tmp_path, target):
    from hostrun.cleanup import initialize_layout, InstanceInvalid
    from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
    from hostrun.embedded_agent import configure
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    configure(instance['home'], provider='test', model='first', api_key='before')
    snapshot = backup_owned_data(instance['home'])
    original = instance['home'] / 'agent/model.json'
    backup = instance['home'] / 'upgrade-backups' / snapshot['snapshot_id'] / 'agent/model.json'
    changed = original if target == 'original' else backup
    if target != 'backup_content':
        changed.rename(changed.with_suffix('.retained'))
    changed.write_text('USER REPLACEMENT', encoding='utf-8')
    before = original.read_bytes()
    with pytest.raises(InstanceInvalid):
        restore_owned_data(instance['home'], snapshot['snapshot_id'])
    assert changed.read_text(encoding='utf-8') == 'USER REPLACEMENT'
    assert original.read_bytes() == before


def test_data_backup_refuses_external_wal_mode_without_creating_sidecars(tmp_path):
    import sqlite3
    from contextlib import closing
    from hostrun.cleanup import initialize_layout, InstanceInvalid
    from hostrun.managed_upgrade_data import backup_owned_data
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    AgentService(instance['home'], token='test')
    path = instance['home'] / 'horizon.sqlite3'
    journal = path.with_name(path.name + '-journal')
    retained = path.with_name('saved-journal')
    journal.rename(retained)
    with closing(sqlite3.connect(path)) as db:
        assert db.execute('PRAGMA journal_mode=WAL').fetchone()[0] == 'wal'
    retained.rename(journal)
    before = path.read_bytes()
    with pytest.raises(InstanceInvalid):
        backup_owned_data(instance['home'])
    assert path.read_bytes() == before
    assert not (instance['home'] / 'upgrade-backups').exists()
    assert not path.with_name(path.name + '-wal').exists()
    assert not path.with_name(path.name + '-shm').exists()


def test_internal_code_rollback_interrupted_rename_blocks_then_retries(tmp_path, monkeypatch):
    import ctypes
    import json
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.managed_upgrade import stage_code_transaction, rollback_code_transaction
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    second = _build(tmp_path.parent / 'second', version='0.2.0')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    code = instance['code'] / 'current'
    old_id = (code / 'README.md').stat().st_ino
    transaction = stage_code_transaction(code, instance['home'], from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    original = ctypes.WinDLL
    kernel = original('kernel32', use_last_error=True)
    moves = 0
    def set_info(handle, kind, buffer, size):
        nonlocal moves
        kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
        if kind == 3:
            moves += 1
            if moves == 2:
                ctypes.set_last_error(32)
                return 0
        return kernel.SetFileInformationByHandle(handle, kind, buffer, size)
    class Proxy:
        def __getattr__(self, name):
            return set_info if name == 'SetFileInformationByHandle' else getattr(kernel, name)
    with monkeypatch.context() as patch:
        patch.setattr(ctypes, 'WinDLL', lambda name, *a, **kw: Proxy() if name == 'kernel32' else original(name, *a, **kw))
        with pytest.raises(OSError):
            rollback_code_transaction(code, instance['home'], transaction['transaction_id'])
    with pytest.raises(InstanceInvalid):
        AgentService(instance['home'], token='test')
    assert rollback_code_transaction(code, instance['home'])['status'] == 'restored'
    assert json.loads((code / 'manifest.json').read_text())['version'] == '0.1.0'
    assert (code / 'README.md').stat().st_ino == old_id


@pytest.mark.parametrize('target', ['current', 'backup', 'backup_content'])
def test_internal_code_rollback_preserves_replacements(tmp_path, target):
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.managed_upgrade import stage_code_transaction, rollback_code_transaction
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    second = _build(tmp_path.parent / 'second', version='0.2.0')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    code = instance['code'] / 'current'
    transaction = stage_code_transaction(code, instance['home'], from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    changed = code / 'README.md' if target == 'current' else code / '.horizon/upgrades' / transaction['transaction_id'] / 'old/README.md'
    if target != 'backup_content': changed.rename(changed.with_suffix('.retained'))
    changed.write_text('USER FILE', encoding='utf-8')
    before = (code / 'manifest.json').read_bytes()
    with pytest.raises(InstanceInvalid):
        rollback_code_transaction(code, instance['home'], transaction['transaction_id'])
    assert changed.read_text(encoding='utf-8') == 'USER FILE'
    assert (code / 'manifest.json').read_bytes() == before


@pytest.mark.parametrize('phase', ['before_rename', 'after_rename'])
def test_code_rollback_recovers_process_exit_between_alias_receipts(tmp_path, phase):
    import json
    import os
    import subprocess
    import sys
    from test_dist_install import _build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.managed_upgrade import stage_code_transaction, rollback_code_transaction
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    second = _build(tmp_path.parent / 'second', version='0.2.0')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    code = instance['code'] / 'current'
    old_id = (code / 'README.md').stat().st_ino
    transaction = stage_code_transaction(code, instance['home'], from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    script = '''
import ctypes, os, sys
from hostrun.managed_upgrade import rollback_code_transaction
original = ctypes.WinDLL
kernel = original('kernel32', use_last_error=True)
def set_info(handle, kind, buffer, size):
    kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
    if kind == 3 and sys.argv[4] == 'before_rename': os._exit(77)
    result = kernel.SetFileInformationByHandle(handle, kind, buffer, size)
    if kind == 3 and result: os._exit(77)
    return result
class Proxy:
    def __getattr__(self, name):
        return set_info if name == 'SetFileInformationByHandle' else getattr(kernel, name)
ctypes.WinDLL = lambda name, *a, **kw: Proxy() if name == 'kernel32' else original(name, *a, **kw)
rollback_code_transaction(sys.argv[1], sys.argv[2], sys.argv[3])
'''
    process = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, str(code), str(instance['home']),
                              transaction['transaction_id'], phase], env=os.environ.copy(), capture_output=True, timeout=10)
    assert process.returncode == 77, process.stderr
    with pytest.raises(InstanceInvalid): AgentService(instance['home'], token='test')
    assert rollback_code_transaction(code, instance['home'])['status'] == 'restored'
    assert (code / 'README.md').stat().st_ino == old_id
    assert json.loads((code / 'manifest.json').read_text())['version'] == '0.1.0'


@pytest.mark.parametrize('mode', ['normal', 'missing', 'tampered', 'failure', 'no_database_snapshot'])
def test_target_package_schema_entry_runs_verified_target_code(tmp_path, mode):
    import json
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.managed_upgrade_data import backup_owned_data, restore_owned_data
    from hostrun.managed_upgrade_initialize import initialize_target_schema
    from hostrun.managed_database import database_connection
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    home = instance['home']
    if mode == 'no_database_snapshot':
        snapshot = backup_owned_data(home)
    service = AgentService(home, token='test')
    task = service.create_task({'schema_version': 1, 'operation_id': 'first', 'title': 'legacy'}, token='test')
    with database_connection(home) as db, db:
        data = json.loads(db.execute('SELECT result FROM agent_tasks').fetchone()[0])
        data.pop('session_id')
        db.execute('UPDATE agent_tasks SET result=?', (json.dumps(data),))
    if mode != 'no_database_snapshot':
        snapshot = backup_owned_data(home)
    original = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    target = original.replace("task['session_id'] = str(uuid.uuid4())", "task['session_id'] = '11111111-1111-4111-8111-111111111111'")
    if mode == 'missing':
        target = target.replace('def initialize_database(', 'def unsupported_schema(')
    if mode == 'failure':
        target = target.replace("db.execute('BEGIN IMMEDIATE')", "db.execute('CREATE TABLE target_partial(value TEXT)')\n        raise RuntimeError('TARGET-SCHEMA-FAILURE')", 1)
    source = _write_tree(tmp_path.parent / 'target-source', {**PACKAGE_FILES, 'hostrun/agent_service.py': target})
    package = build(source=source, out=tmp_path.parent / 'package', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])
    manifest_sha = json.loads(Path(package['digest']).read_text())['manifest_sha256']
    code = instance['code'] / 'current'
    database = home / 'horizon.sqlite3'
    before = database.read_bytes()
    if mode == 'no_database_snapshot':
        result = initialize_target_schema(code, home, manifest_sha256=manifest_sha, snapshot_id=snapshot['snapshot_id'])
        assert result == {'status': 'blocked', 'reason': 'schema_database_snapshot_unavailable'}
        assert database.read_bytes() == before
        AgentService(home, token='test')
        return
    if mode == 'tampered':
        with (code / 'hostrun/agent_service.py').open('ab') as stream:
            stream.write(b'\n# changed target bytes\n')
        with pytest.raises(InstanceInvalid):
            initialize_target_schema(code, home, manifest_sha256=manifest_sha, snapshot_id=snapshot['snapshot_id'])
        assert database.read_bytes() == before
        return
    if mode == 'failure':
        with pytest.raises(RuntimeError, match='TARGET-SCHEMA-FAILURE'):
            initialize_target_schema(code, home, manifest_sha256=manifest_sha, snapshot_id=snapshot['snapshot_id'])
        with pytest.raises(InstanceInvalid): AgentService(home, token='test')
        assert restore_owned_data(home, snapshot['snapshot_id'])['status'] == 'restored'
        with database_connection(home) as db:
            assert not db.execute("SELECT name FROM sqlite_master WHERE name='target_partial'").fetchall()
        assert AgentService(home, token='test').list_tasks(token='test')[0]['task_id'] == task['task_id']
        return
    result = initialize_target_schema(code, home, manifest_sha256=manifest_sha, snapshot_id=snapshot['snapshot_id'])
    if mode == 'missing':
        assert result == {'status': 'blocked', 'reason': 'target_schema_entry_unavailable'}
        assert database.read_bytes() == before
        return
    assert result['status'] == 'initialized'
    tasks = AgentService(home, token='test').list_tasks(token='test')
    assert tasks[0]['task_id'] == task['task_id']
    assert tasks[0]['session_id'] == '11111111-1111-4111-8111-111111111111'
    assert not (code / 'hostrun/__pycache__').exists()


@pytest.mark.parametrize('schema_failure', [False, True])
def test_managed_public_upgrade_coordinates_schema_and_enrolled_version(tmp_path, schema_failure):
    import json
    from test_dist_install import _build, _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package, cleanup_instance
    from hostrun.agent_service import AgentService
    from hostrun.desktop_upgrade import upgrade as run_upgrade
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    home = instance['home']
    task = AgentService(home, token='test').create_task(
        {'schema_version': 1, 'operation_id': 'before', 'title': 'preserved'}, token='test')
    original = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    target = original.replace("db.execute('BEGIN IMMEDIATE')", "db.execute('CREATE TABLE target_schema_evidence(value TEXT)')\n        db.execute('BEGIN IMMEDIATE')", 1)
    if schema_failure:
        target = target.replace("db.execute('BEGIN IMMEDIATE')", "raise RuntimeError('TARGET_SCHEMA_FAILURE')", 1)
    source = _write_tree(tmp_path.parent / 'target-source', {**PACKAGE_FILES, 'hostrun/agent_service.py': target})
    second = build(source=source, out=tmp_path.parent / 'second', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    old_id = (instance['code'] / 'current/README.md').stat().st_ino
    result = run_upgrade(instance['code'] / 'current', home,
                         from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    if schema_failure:
        assert result == {'status': 'blocked', 'reason': 'upgrade_commit_failed', 'recovery': 'restored'}
        assert not (home / 'version.json').exists()
        assert (instance['code'] / 'current/README.md').stat().st_ino == old_id
        assert json.loads((instance['code'] / 'current/manifest.json').read_text())['version'] == '0.1.0'
        assert AgentService(home, token='test').list_tasks(token='test')[0]['task_id'] == task['task_id']
        from hostrun.managed_database import database_connection
        with database_connection(home) as db:
            assert not db.execute("SELECT name FROM sqlite_master WHERE name='target_schema_evidence'").fetchone()
        return
    assert result['status'] == 'ok'
    assert json.loads((home / 'version.json').read_text())['version'] == '0.2.0'
    assert AgentService(home, token='test').list_tasks(token='test')[0]['task_id'] == task['task_id']
    from hostrun.managed_database import database_connection
    with database_connection(home) as db:
        assert db.execute("SELECT name FROM sqlite_master WHERE name='target_schema_evidence'").fetchone()
    cleaned = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'joint-report', confirmation=instance['instance_id'])
    assert cleaned['status'] == 'cleaned'
    assert not home.exists()


@pytest.mark.parametrize('previous_version', [False, True])
@pytest.mark.parametrize('failure_phase', ['before_publish', 'after_publish'])
def test_internal_upgrade_recovers_version_publication_receipt_failure(tmp_path, monkeypatch, previous_version, failure_phase):
    import json
    import os
    from test_dist_install import _build, _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package
    from hostrun.agent_service import AgentService
    from hostrun.managed_upgrade_operation import run_upgrade
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    home, code = instance['home'], instance['code'] / 'current'
    AgentService(home, token='test')
    target = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    source = _write_tree(tmp_path.parent / 'target-source', {**PACKAGE_FILES, 'hostrun/agent_service.py': target})
    second = build(source=source, out=tmp_path.parent / 'second', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    if previous_version:
        assert run_upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])['status'] == 'ok'
    version = home / 'version.json'
    before_version = version.read_bytes() if previous_version else None
    before_version_id = version.stat().st_ino if previous_version else None
    before_code = (code / 'README.md').stat().st_ino
    before_manifest = (code / 'manifest.json').read_bytes()
    failed = False
    def replace(source, destination):
        nonlocal failed
        if failure_phase == 'after_publish' and not failed and Path(destination) == tmp_path / (instance['instance_id'] + '.json') and version.exists() and version.stat().st_ino != before_version_id:
            failed = True
            raise PermissionError('VERSION_RECEIPT_FAILURE')
    intercept_registration_publish(replace, monkeypatch)
    if failure_phase == 'before_publish':
        import ctypes
        from ctypes import wintypes as w
        from hostrun.windows_cleanup import io_path
        native = ctypes.WinDLL
        kernel = native('kernel32', use_last_error=True)
        class RenameInfo(ctypes.Structure):
            _fields_ = [('ReplaceIfExists', w.BOOL), ('RootDirectory', w.HANDLE),
                        ('FileNameLength', w.DWORD), ('FileName', w.WCHAR * 1)]
        def set_info(handle, kind, buffer, size):
            nonlocal failed
            kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
            if kind == 3:
                info = ctypes.cast(buffer, ctypes.POINTER(RenameInfo)).contents
                destination = ctypes.wstring_at(ctypes.addressof(info) + RenameInfo.FileName.offset, info.FileNameLength // 2)
                if not failed and Path(destination) == io_path(version):
                    failed = True
                    ctypes.set_last_error(5)
                    return 0
            return kernel.SetFileInformationByHandle(handle, kind, buffer, size)
        class Proxy:
            def __getattr__(self, name):
                return set_info if name == 'SetFileInformationByHandle' else getattr(kernel, name)
        monkeypatch.setattr(ctypes, 'WinDLL', lambda name, *a, **kw: Proxy() if name == 'kernel32' else native(name, *a, **kw))
    result = run_upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    assert failed
    assert result == {'status': 'blocked', 'reason': 'upgrade_commit_failed', 'recovery': 'restored'}
    assert (code / 'README.md').stat().st_ino == before_code
    assert (code / 'manifest.json').read_bytes() == before_manifest
    if previous_version:
        assert version.read_bytes() == before_version
        assert version.stat().st_ino == before_version_id
    else:
        assert not version.exists()
    AgentService(home, token='test')
    assert run_upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])['status'] == 'ok'


@pytest.mark.parametrize('failure', ['sharing_conflict', 'missing_initializer'])
def test_internal_upgrade_recovers_stage_and_initializer_refusal(tmp_path, monkeypatch, failure):
    import ctypes
    import json
    from test_dist_install import _build, _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package
    from hostrun.agent_service import AgentService
    from hostrun.managed_upgrade_operation import run_upgrade
    from hostrun.windows_cleanup import PinnedEntry
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    home, code = instance['home'], instance['code'] / 'current'
    task = AgentService(home, token='test').create_task({'schema_version': 1, 'operation_id': 'before', 'title': 'preserved'}, token='test')
    target = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    def package(name, module, version):
        source = _write_tree(tmp_path.parent / (name + '-source'), {**PACKAGE_FILES, 'hostrun/agent_service.py': module})
        return build(source=source, out=tmp_path.parent / name, version=version, channel='stable', commit='test', compat=_host_compat())
    good = package('good', target, '0.2.0')
    assert run_upgrade(code, home, from_source=good['artifact']['path'], sha256=good['artifact']['sha256'])['status'] == 'ok'

    attempted = package('attempted', target.replace('def initialize_database(', 'def unavailable_schema(') if failure == 'missing_initializer' else target, '0.3.0')
    before_manifest = (code / 'manifest.json').read_bytes()
    before_version = (home / 'version.json').read_bytes()
    before_id = (code / 'README.md').stat().st_ino
    conflict_observed = []
    if failure == 'sharing_conflict':
        from hostrun.windows_cleanup import io_path
        held = PinnedEntry(code / 'README.md')
        native = ctypes.WinDLL
        kernel = native('kernel32', use_last_error=True)
        def create_file(path, access, *args):
            kernel.CreateFileW.argtypes = create_file.argtypes
            kernel.CreateFileW.restype = create_file.restype
            result = kernel.CreateFileW(path, access, *args)
            if Path(path) == io_path(code / 'README.md') and access & 0x10000 and held.handle is not None:
                error = ctypes.get_last_error()
                conflict_observed.append(result == ctypes.c_void_p(-1).value and error == 32)
                held.close()
                ctypes.set_last_error(error)
            return result
        class Proxy:
            def __getattr__(self, name):
                return create_file if name == 'CreateFileW' else getattr(kernel, name)
        monkeypatch.setattr(ctypes, 'WinDLL', lambda name, *a, **kw: Proxy() if name == 'kernel32' else native(name, *a, **kw))
    result = run_upgrade(code, home, from_source=attempted['artifact']['path'], sha256=attempted['artifact']['sha256'])
    assert result == {'status': 'blocked', 'reason': 'upgrade_commit_failed', 'recovery': 'restored'}
    if failure == 'sharing_conflict':
        assert conflict_observed == [True]
    assert (code / 'manifest.json').read_bytes() == before_manifest
    assert (code / 'README.md').stat().st_ino == before_id
    assert (home / 'version.json').read_bytes() == before_version
    assert AgentService(home, token='test').list_tasks(token='test')[0]['task_id'] == task['task_id']
    assert run_upgrade(code, home, from_source=good['artifact']['path'], sha256=good['artifact']['sha256'])['status'] == 'ok'


@pytest.mark.parametrize(('phase', 'damage'), [
    ('backup', None), ('code_move', None), ('schema_write', None),
    ('version_before', None), ('version_after', None),
    ('backup', 'replacement'), ('version_after', 'replacement'),
    ('code_move', 'wrong_artifact'),
    *[(f'batch_{direction}_{position}', None) for direction in ('old', 'new') for position in (1, 16, 32, 33, 256, 257)],
    ('batch_old_16', 'code_replacement'), ('batch_new_16', 'code_replacement'),
    ('batch_old_16', 'recover_exit'), ('batch_new_16', 'recover_exit'),
    ('batch_new_257', 'recover_exit_256'), ('batch_new_257', 'recover_exit_257')])
def test_internal_upgrade_recovers_code_move_process_exit(tmp_path, phase, damage):
    import json
    import os
    import subprocess
    import sys
    from test_dist_install import _build, _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package, InstanceInvalid
    from hostrun.agent_service import AgentService
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    extra = {}
    if phase.startswith('batch_'):
        position = int(phase.rsplit('_', 1)[1])
        extra = {f'hostrun/payload/file-{i:03}.txt': 'original' for i in range(max(40, position))}
    if extra:
        initial_source = _write_tree(tmp_path.parent / 'initial-source', {**PACKAGE_FILES, **extra})
        first = build(source=initial_source, out=tmp_path.parent / 'initial', version='0.1.0', channel='stable', commit='test', compat=_host_compat())
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    home, code = instance['home'], instance['code'] / 'current'
    AgentService(home, token='test')
    from hostrun import embedded_agent
    embedded_agent.configure(home, provider='horizon-test', model='test-model', api_key='RECOVERY_SECRET')
    credentials = (home / 'agent/model.json').read_bytes()
    target = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    if phase == 'schema_write':
        target = target.replace("db.execute('BEGIN IMMEDIATE')", "db.execute('CREATE TABLE interrupted_schema(value TEXT)')\n        __import__('os')._exit(77)", 1)
    source = _write_tree(tmp_path.parent / 'target-source', {**PACKAGE_FILES, **{name: 'updated' for name in extra}, 'hostrun/agent_service.py': target})
    second = build(source=source, out=tmp_path.parent / 'second', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    original_id = (code / 'README.md').stat().st_ino
    original_ids = {name: (code / name).stat().st_ino for name in extra}
    script = '''
import ctypes, os, sys
from ctypes import wintypes as w
from pathlib import Path
from hostrun.managed_upgrade_operation import run_upgrade
from hostrun.windows_cleanup import io_path
native = ctypes.WinDLL
kernel = native('kernel32', use_last_error=True)
phase = sys.argv[5]
rename_count = 0
class RenameInfo(ctypes.Structure):
    _fields_ = [('ReplaceIfExists', w.BOOL), ('RootDirectory', w.HANDLE),
                ('FileNameLength', w.DWORD), ('FileName', w.WCHAR * 1)]
def set_info(handle, kind, buffer, size):
    global rename_count
    kernel.SetFileInformationByHandle.argtypes = set_info.argtypes
    is_version = False
    if kind == 3:
        info = ctypes.cast(buffer, ctypes.POINTER(RenameInfo)).contents
        destination = ctypes.wstring_at(ctypes.addressof(info) + RenameInfo.FileName.offset, info.FileNameLength // 2)
        is_version = Path(destination) == io_path(Path(sys.argv[2]) / 'version.json')
        if is_version and phase == 'version_before': os._exit(77)
    result = kernel.SetFileInformationByHandle(handle, kind, buffer, size)
    if kind == 3 and result and phase.startswith('batch_'):
        direction, position = phase.split('_')[1:]
        relative = Path(destination).relative_to(io_path(Path(sys.argv[1]))).as_posix()
        matches = '/old/' in relative if direction == 'old' else not relative.startswith('.horizon/upgrades/')
        if matches:
            rename_count += 1
            if rename_count == int(position): os._exit(77)
    if kind == 3 and result and (phase == 'code_move' or (is_version and phase == 'version_after')): os._exit(77)
    return result
sys.path.insert(0,str(Path.cwd()/'tests'))
from native_registration import is_registration_write
def write_file(*args):
    kernel.WriteFile.argtypes = write_file.argtypes
    if is_registration_write(kernel, args[0]): return kernel.WriteFile(*args)
    result = kernel.WriteFile(*args)
    if result and phase == 'backup': os._exit(77)
    return result
class Proxy:
    def __getattr__(self, name):
        if name == 'SetFileInformationByHandle': return set_info
        if name == 'WriteFile': return write_file
        return getattr(kernel, name)
ctypes.WinDLL = lambda name, *a, **kw: Proxy() if name == 'kernel32' else native(name, *a, **kw)
result = run_upgrade(sys.argv[1], sys.argv[2], from_source=sys.argv[3], sha256=sys.argv[4])
print({key: result.get(key) for key in ('status', 'reason', 'recovery')}, flush=True)
'''
    args = [str(code), str(home), str(second['artifact']['path']), second['artifact']['sha256'], phase]
    process = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, *args], env=os.environ.copy(), capture_output=True, timeout=15)
    assert process.returncode == 77, (process.stdout, process.stderr)
    with pytest.raises(InstanceInvalid): AgentService(home, token='test')
    if damage == 'replacement':
        changed = home / ('version.json' if phase == 'version_after' else 'agent/model.json')
        changed.rename(changed.with_suffix('.retained'))
        changed.write_bytes(b'USER_REPLACEMENT')
    if damage == 'code_replacement':
        changed = next(path for path in code.rglob('*') if path.is_file() and '.horizon' not in path.relative_to(code).parts)
        changed.rename(changed.with_suffix('.retained'))
        changed.write_bytes(b'USER_REPLACEMENT')
    from hostrun.desktop_upgrade import upgrade
    assert upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256']) == {
        'status': 'blocked', 'reason': 'managed_upgrade_recovery_pending'}
    digest = '0' * 64 if damage == 'wrong_artifact' else second['artifact']['sha256']
    import shutil
    tool = tmp_path.parent / 'independent-tool'
    repository = Path(__file__).resolve().parents[1]
    shutil.copytree(repository / 'hostrun', tool / 'hostrun', ignore=shutil.ignore_patterns('__pycache__'))
    shutil.copyfile(repository / 'common.py', tool / 'common.py')
    if damage and damage.startswith('recover_exit'):
        recovery_position = int(damage.rsplit('_', 1)[-1]) if damage != 'recover_exit' else 1
        recovery_script = '''
import ctypes,os,sys
from hostrun.managed_upgrade_operation import recover_upgrade
native=ctypes.WinDLL
kernel=native('kernel32',use_last_error=True)
rename_count=0
def set_info(*args):
    global rename_count
    kernel.SetFileInformationByHandle.argtypes=set_info.argtypes
    result=kernel.SetFileInformationByHandle(*args)
    if args[1]==3 and result:
        rename_count += 1
        if rename_count == int(sys.argv[4]): os._exit(78)
    return result
class Proxy:
    def __getattr__(self,name):
        return set_info if name=='SetFileInformationByHandle' else getattr(kernel,name)
ctypes.WinDLL=lambda name,*a,**kw: Proxy() if name=='kernel32' else native(name,*a,**kw)
recover_upgrade(sys.argv[1],sys.argv[2],sha256=sys.argv[3])
'''
        interrupted = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', recovery_script, str(code), str(home), digest, str(recovery_position)],
                                     cwd=tool, env={**os.environ, 'PYTHONPATH': str(tool)}, capture_output=True, timeout=15)
        assert interrupted.returncode == 78, interrupted.stderr
        damage = None
    recovery_entry = '''
import json,runpy,sys
def trace(frame,event,arg):
    if event=='exception' and frame.f_code.co_name=='recover_upgrade' and frame.f_code.co_filename.endswith('managed_upgrade_operation.py'):
        error=arg[1]
        print(json.dumps({'function':frame.f_code.co_name,'class':type(error).__name__,
                          'errno':getattr(error,'errno',None),'winerror':getattr(error,'winerror',None)}),file=sys.stderr)
    return trace
sys.settrace(trace)
sys.argv=['hostrun.cleanup_cli',*sys.argv[1:]]
runpy.run_module('hostrun.cleanup_cli',run_name='__main__')
'''
    process = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', recovery_entry, 'recover',
                              instance['instance_id'], '--sha256', digest], cwd=tool,
                             env={**os.environ, 'PYTHONPATH': str(tool)},
                             capture_output=True, text=True, encoding='utf-8', timeout=15)
    assert process.returncode == (2 if damage else 0), process.stderr
    if damage:
        assert json.loads(process.stdout)['status'] == 'blocked'
        assert json.loads(process.stdout)['reason'] == ('recovery_artifact_mismatch' if damage == 'wrong_artifact' else 'upgrade_recovery_failed')
        if damage in ('replacement', 'code_replacement'): assert changed.read_bytes() == b'USER_REPLACEMENT'
        with pytest.raises(InstanceInvalid): AgentService(home, token='test')
        return
    assert json.loads(process.stdout)['status'] == 'restored', process.stderr
    assert (code / 'README.md').stat().st_ino == original_id
    assert all((code / name).stat().st_ino == identity and (code / name).read_text() == 'original'
               for name, identity in original_ids.items())
    assert json.loads((code / 'manifest.json').read_text())['version'] == '0.1.0'
    assert not (home / 'version.json').exists()
    assert (home / 'agent/model.json').read_bytes() == credentials
    AgentService(home, token='test')
    from hostrun.managed_database import database_connection
    with database_connection(home) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='interrupted_schema'").fetchone()


@pytest.mark.parametrize('refusal', ['digest', 'arch', 'python', 'self'])
def test_managed_public_upgrade_refuses_incompatible_or_self_target(tmp_path, monkeypatch, refusal):
    import sys
    from test_dist_install import _build, _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package
    from hostrun.agent_service import AgentService
    from hostrun.desktop_upgrade import upgrade
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    first = _build(tmp_path.parent / 'first')
    install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])
    home, code = instance['home'], instance['code'] / 'current'
    AgentService(home, token='test')
    before = (home / 'horizon.sqlite3').read_bytes()
    manifest = (code / 'manifest.json').read_bytes()
    compat = _host_compat()
    if refusal == 'arch': compat['arch'] = 'arm64' if compat['arch'] != 'arm64' else 'x64'
    if refusal == 'python': compat['python'] = '>=99.0'
    source = _write_tree(tmp_path.parent / 'target', PACKAGE_FILES)
    package = build(source=source, out=tmp_path.parent / 'package', version='0.2.0', channel='stable', commit='test', compat=compat)
    if refusal == 'self': monkeypatch.setattr(sys, 'executable', str(code / 'runtime/python.exe'))
    result = upgrade(code, home, from_source=package['artifact']['path'],
                     sha256='0' * 64 if refusal == 'digest' else package['artifact']['sha256'])
    expected = {'digest': 'artifact_digest_mismatch', 'arch': 'compat_arch_mismatch',
                'python': 'compat_python_mismatch', 'self': 'upgrader_inside_target'}
    assert result['status'] == 'blocked' and result['reason'] == expected[refusal]
    assert (home / 'horizon.sqlite3').read_bytes() == before
    assert (code / 'manifest.json').read_bytes() == manifest
    assert not (home / 'version.json').exists()
    assert not (home / 'upgrade-backups').exists()


def test_public_upgrade_refuses_external_python_importing_target_tool(tmp_path):
    import json
    import os
    import subprocess
    import sys
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package
    from hostrun.agent_service import AgentService
    repository = Path(__file__).resolve().parents[1]
    files = {**PACKAGE_FILES, 'common.py': (repository / 'common.py').read_text(encoding='utf-8')}
    files.update({'hostrun/' + path.name: path.read_text(encoding='utf-8') for path in (repository / 'hostrun').glob('*.py')})
    source = _write_tree(tmp_path.parent / 'source', files)
    package = build(source=source, out=tmp_path.parent / 'package', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])
    code, home = instance['code'] / 'current', instance['home']
    AgentService(home, token='test')
    before = (code / 'manifest.json').read_bytes()
    script = "import json,sys;from hostrun.desktop_upgrade import upgrade;print(json.dumps(upgrade(sys.argv[1],sys.argv[2],from_source=sys.argv[3],sha256=sys.argv[4])))"
    result = subprocess.run([sys.executable, '-X', 'utf8', '-c', script, str(code), str(home), str(package['artifact']['path']), package['artifact']['sha256']],
                            cwd=code, env={**os.environ, 'PYTHONPATH': str(code)}, capture_output=True, text=True, encoding='utf-8', timeout=30)
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == {'status': 'blocked', 'reason': 'upgrader_inside_target'}
    assert (code / 'manifest.json').read_bytes() == before
    assert not (home / 'version.json').exists()
    assert not (home / 'upgrade-backups').exists()


def test_managed_install_supports_deep_package_staging_without_changing_inventory_paths(tmp_path):
    import json
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package, preview, cleanup_instance
    from hostrun.windows_cleanup import io_path
    relative = 'harness/base/node_modules/' + 'segment-' * 7 + '/deep_module.json'
    source = _write_tree(tmp_path.parent / 'source', {**PACKAGE_FILES, relative: '{"owned":true}'})
    package = build(source=source, out=tmp_path.parent / 'package', version='0.2.0', channel='stable', commit='test', compat=_host_compat())
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    staged = code / '.horizon/staging' / package['artifact']['sha256'][:16] / relative
    assert len(str(staged)) > 260
    result = install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])
    assert result['status'] == 'ok', result
    assert json.loads(io_path(code / relative).read_text()) == {'owned': True}
    plan = preview(tmp_path, instance['instance_id'])
    assert str(code / relative) in plan['registered_file_candidates']
    assert all(not path.startswith('\\\\?\\') for path in plan['registered_file_candidates'])
    assert cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports', confirmation=instance['instance_id'])['status'] == 'cleaned'


@pytest.mark.parametrize('schema_failure', [False, True])
def test_public_upgrade_handles_deep_installed_code_and_rollback(tmp_path, schema_failure):
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, install_test_package
    from hostrun.agent_service import AgentService
    from hostrun.desktop_upgrade import upgrade
    from hostrun.windows_cleanup import io_path
    relative = 'harness/base/node_modules/' + 'segment-' * 9 + '/' + 'deep-' * 8 + 'module.json'
    module = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    packages = tmp_path.parents[2] / ('packages-' + str(schema_failure))
    def package(name, version, payload, target):
        source = _write_tree(packages / (name + '-src'), {**PACKAGE_FILES, relative: payload, 'hostrun/agent_service.py': target})
        return build(source=source, out=packages / name, version=version, channel='stable', commit='test', compat=_host_compat())
    first = package('first', '0.1.0', 'original deep contents', module)
    target = module.replace("db.execute('BEGIN IMMEDIATE')", "raise RuntimeError('TARGET_SCHEMA_FAILURE')", 1) if schema_failure else module
    second = package('second', '0.2.0', 'updated deep contents', target)
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    assert install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])['status'] == 'ok'
    home, code = instance['home'], instance['code'] / 'current'
    AgentService(home, token='test')

    deep = code / relative
    assert len(str(deep)) > 260
    before_id = io_path(deep).stat().st_ino
    result = upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    if schema_failure:
        assert result == {'status': 'blocked', 'reason': 'upgrade_commit_failed', 'recovery': 'restored'}
        assert io_path(deep).read_text() == 'original deep contents'
        assert io_path(deep).stat().st_ino == before_id
        operations = list((code / '.horizon/upgrades').iterdir())
        assert len(operations) == 1
        assert io_path(operations[0] / 'failed' / relative).read_text() == 'updated deep contents'
    else:
        assert result['status'] == 'ok', result
        assert io_path(deep).read_text() == 'updated deep contents'
    AgentService(home, token='test')



@pytest.mark.parametrize('receipt_failure,directory_count,write_limit', [(False, 65, 31), (True, 65, 31), (False, 320, 56)])
def test_public_upgrade_bounds_registration_io_for_many_files(tmp_path, monkeypatch, receipt_failure, directory_count, write_limit):
    import time
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun import cleanup
    from hostrun.agent_service import AgentService
    from hostrun.desktop_upgrade import upgrade
    module = (Path(__file__).resolve().parents[1] / 'hostrun/agent_service.py').read_text(encoding='utf-8')
    def package(version):
        files = {**PACKAGE_FILES, 'hostrun/agent_service.py': module,
                 **{f'hostrun/payload/dir-{i:03}/file.txt': version for i in range(directory_count)}}
        source = _write_tree(tmp_path.parent / ('source-' + version), files)
        return build(source=source, out=tmp_path.parent / version, version=version,
                     channel='stable', commit='test', compat=_host_compat())
    first, second = package('0.1.0'), package('0.2.0')
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    assert cleanup.install_test_package(tmp_path, instance['instance_id'], first['artifact']['path'], first['artifact']['sha256'])['status'] == 'ok'
    home, code = instance['home'], instance['code'] / 'current'
    AgentService(home, token='test')
    writes, byte_counts = [], []
    original = cleanup._write_registration
    failed_names, prior_names = [], []
    def measured(path, record):
        transaction = next(iter(record.get('code_transactions', {}).values()), {})
        after = list(transaction.get('after', {}))
        if receipt_failure and not failed_names and len(after) > 32:
            failed_names.extend(after[32:])
            prior_names.extend(after[:32])
            raise OSError('Injected second creation receipt failure')
        original(path, record)
        writes.append(1)
        byte_counts.append(path.stat().st_size)
    monkeypatch.setattr(cleanup, '_write_registration', measured)
    started = time.perf_counter()
    result = upgrade(code, home, from_source=second['artifact']['path'], sha256=second['artifact']['sha256'])
    elapsed = time.perf_counter() - started
    print({'upgrade_seconds': round(elapsed, 3), 'registration_writes': len(writes), 'registration_bytes': sum(byte_counts)})
    if receipt_failure:
        assert result == {'status': 'blocked', 'reason': 'upgrade_commit_failed', 'recovery': 'restored'}
        assert len(failed_names) == 32
        operation = next((code / '.horizon/upgrades').iterdir())
        assert all(not (operation / 'new' / name).exists() for name in failed_names)
        import zipfile
        with zipfile.ZipFile(second['artifact']['path']) as archive:
            assert all((operation / 'new' / name).read_bytes() == archive.read(name) for name in prior_names)
        assert all((code / f'hostrun/payload/dir-{i:03}/file.txt').read_text() == '0.1.0' for i in range(directory_count))
        AgentService(home, token='test')
        return
    assert result['status'] == 'ok', result
    assert all((code / f'hostrun/payload/dir-{i:03}/file.txt').read_text() == '0.2.0' for i in range(directory_count))
    AgentService(home, token='test')
    assert len(writes) <= write_limit


@pytest.mark.parametrize('replacement', [False, True])
@pytest.mark.parametrize('write_position', [2, 33])
def test_interrupted_first_install_cleans_only_creation_enrolled_files(tmp_path, replacement, write_position):
    import os
    import subprocess
    import sys
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun.cleanup import initialize_layout, preview, cleanup_instance, install_test_package
    source = _write_tree(tmp_path.parent / 'source', {**PACKAGE_FILES,
                         **{f'hostrun/payload/file-{i:03}.txt': 'package contents' for i in range(65)}})
    package = build(source=source, out=tmp_path.parent / 'package', version='0.1.0', channel='stable', commit='test', compat=_host_compat())
    instance = prepare_instance(tmp_path)
    initialize_layout(tmp_path, instance['instance_id'])
    script = '''
import ctypes,os,sys
sys.path.insert(0,os.path.join(os.getcwd(),'tests'))
from native_registration import is_registration_write
from hostrun.cleanup import install_test_package
native=ctypes.WinDLL
kernel=native('kernel32',use_last_error=True)
count=0
def write(*args):
    global count
    kernel.WriteFile.argtypes=write.argtypes
    if is_registration_write(kernel, args[0]): return kernel.WriteFile(*args)
    count+=1
    if count==int(sys.argv[5]):
        args=list(args);args[2]=max(1,args[2]//2)
    result=kernel.WriteFile(*args)
    if count==int(sys.argv[5]): os._exit(77)
    return result
class Proxy:
    def __getattr__(self,name):
        return write if name=='WriteFile' else getattr(kernel,name)
ctypes.WinDLL=lambda name,*a,**kw: Proxy() if name=='kernel32' else native(name,*a,**kw)
install_test_package(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4])
'''
    stopped = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script, str(tmp_path), instance['instance_id'],
                              str(package['artifact']['path']), package['artifact']['sha256'], str(write_position)],
                             env=os.environ.copy(), capture_output=True, timeout=15)
    assert stopped.returncode == 77, stopped.stderr
    files = [Path(name) for name in preview(tmp_path, instance['instance_id'])['registered_file_candidates']]
    assert len(files) == (32 if write_position == 2 else 64)
    assert install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])['status'] == 'blocked'
    if replacement:
        changed = files[-1]
        changed.rename(tmp_path.parent / 'original-retained')
        changed.write_text('USER REPLACEMENT')
    result = cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'report', confirmation=instance['instance_id'])
    assert result['status'] == ('partial' if replacement else 'cleaned'), result
    if replacement:
        assert changed.read_text() == 'USER REPLACEMENT'
        assert not files[0].exists()
    else:
        initialize_layout(tmp_path, instance['instance_id'])
        assert install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])['status'] == 'ok'


@pytest.mark.parametrize('phase', ['directory', 'file', 'final'])
def test_first_install_receipt_failure_preserves_pending_and_cleans_owned_files(tmp_path, monkeypatch, phase):
    from test_dist_install import _build
    from hostrun import cleanup
    from hostrun.agent_service import AgentService
    package = _build(tmp_path.parent / 'package')
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    target = code / {'directory': 'hostrun', 'file': 'README.md', 'final': '.horizon/dist.lock.json'}[phase]
    def fail_receipt(source, destination):
        if Path(destination) == instance['registration'] and target.exists() and (phase != 'final' or target.stat().st_size):
            raise OSError('Injected receipt failure')
    with monkeypatch.context() as patch:
        intercept_registration_publish(fail_receipt, patch)
        with pytest.raises(OSError):
            cleanup.install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])
    assert target.exists() == (phase == 'final')
    with pytest.raises(cleanup.InstanceInvalid):
        AgentService(instance['home'], token='test')
    assert not (instance['home'] / 'horizon.sqlite3').exists()
    assert cleanup.cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports', confirmation=instance['instance_id'])['status'] == 'cleaned'


@pytest.mark.parametrize('invalid', ['manifest', 'payload', 'compat'])
def test_first_install_rejects_invalid_package_before_instance_writes(tmp_path, invalid):
    import hashlib
    import json
    import zipfile
    from test_dist_install import _build
    from hostrun import cleanup
    package = _build(tmp_path.parent / 'package')
    altered = tmp_path.parent / 'altered.zip'
    with zipfile.ZipFile(package['artifact']['path']) as source, zipfile.ZipFile(altered, 'w') as target:
        for name in source.namelist():
            content = source.read(name)
            if name == 'manifest.json' and invalid != 'payload':
                manifest = json.loads(content)
                if invalid == 'manifest': manifest['schema_version'] = 999
                else: manifest['compat']['os'] = 'linux'
                content = json.dumps(manifest).encode()
            if name == 'README.md' and invalid == 'payload': content += b'CORRUPTED'
            target.writestr(name, content)
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    before = instance['registration'].read_bytes()
    try:
        result = cleanup.install_test_package(tmp_path, instance['instance_id'], altered, hashlib.sha256(altered.read_bytes()).hexdigest())
        assert result['status'] == 'blocked'
    except cleanup.InstanceInvalid:
        pass
    assert instance['registration'].read_bytes() == before
    assert not list(instance['code'].iterdir())


@pytest.mark.parametrize('phase', ['current', 'directory', 'file'])
def test_first_install_exit_before_receipt_preserves_unknown_empty_entry(tmp_path, phase):
    import os
    import subprocess
    import sys
    from test_dist_install import _build
    from hostrun import cleanup
    package = _build(tmp_path.parent / 'package')
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    target = code / {'current': '.', 'directory': 'hostrun', 'file': 'README.md'}[phase]
    script = '''
import os,sys
from pathlib import Path
from hostrun.cleanup import install_test_package
def stop(source,destination):
    if Path(destination)==Path(sys.argv[1]) and Path(sys.argv[2]).exists(): os._exit(77)
sys.path.insert(0,str(Path.cwd()/'tests'))
from native_registration import intercept_registration_publish, is_registration_write
intercept_registration_publish(stop)
install_test_package(sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6])
'''
    result = subprocess.run([sys.executable, '-B', '-X', 'utf8', '-c', script, str(instance['registration']), str(target),
                             str(tmp_path), instance['instance_id'], str(package['artifact']['path']), package['artifact']['sha256']],
                            env=os.environ.copy(), capture_output=True, timeout=15)
    assert result.returncode == 77, result.stderr
    identity = target.stat().st_ino
    result = cleanup.cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports', confirmation=instance['instance_id'])
    assert result['status'] == 'partial', result
    assert target.stat().st_ino == identity
    assert not list(target.iterdir()) if target.is_dir() else target.read_bytes() == b''


@pytest.mark.parametrize('receipt_failure', [False, True])
def test_first_install_bounds_file_receipts_and_reclaims_only_empty_batch(tmp_path, monkeypatch, receipt_failure):
    import time
    import zipfile
    from test_dist_install import _write_tree, PACKAGE_FILES, _host_compat
    from hostrun.distribution import build
    from hostrun import cleanup
    source = _write_tree(tmp_path.parent / 'source', {**PACKAGE_FILES,
                         **{f'hostrun/payload/file-{i:03}.txt': 'package contents' for i in range(65)}})
    package = build(source=source, out=tmp_path.parent / 'package', version='0.1.0', channel='stable', commit='test', compat=_host_compat())
    instance = prepare_instance(tmp_path)
    cleanup.initialize_layout(tmp_path, instance['instance_id'])
    code = instance['code'] / 'current'
    original = cleanup._write_registration
    writes, byte_counts, failed_names, prior_names = [], [], [], []
    def measured(path, record):
        names = list(record.get('application_inventory', {}))
        if receipt_failure and not failed_names and len(names) >= 64:
            prior_names.extend(names[:32])
            failed_names.extend(names[32:])
            raise OSError('Injected second batch receipt failure')
        original(path, record)
        writes.append(1)
        byte_counts.append(path.stat().st_size)
    monkeypatch.setattr(cleanup, '_write_registration', measured)
    started = time.perf_counter()
    if receipt_failure:
        with pytest.raises(OSError):
            cleanup.install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])
        assert len(failed_names) == 32
        assert all(not (instance['root'] / name).exists() for name in failed_names)
        with zipfile.ZipFile(package['artifact']['path']) as archive:
            assert all((instance['root'] / name).read_bytes() == archive.read(Path(name).relative_to('app/current').as_posix()) for name in prior_names)
    else:
        assert cleanup.install_test_package(tmp_path, instance['instance_id'], package['artifact']['path'], package['artifact']['sha256'])['status'] == 'ok'
        assert all((code / f'hostrun/payload/file-{i:03}.txt').read_text() == 'package contents' for i in range(65))
    print({'install_seconds': round(time.perf_counter() - started, 3), 'registration_writes': len(writes), 'registration_bytes': sum(byte_counts)})
    assert len(writes) < 30
    assert cleanup.cleanup_instance(tmp_path, instance['instance_id'], tmp_path.parent / 'reports', confirmation=instance['instance_id'])['status'] == 'cleaned'

@pytest.mark.parametrize('desktop_lease',[False,True])
def test_managed_database_threads_serialize_shared_lease_entrance(tmp_path,monkeypatch,desktop_lease):
    import threading,time
    from contextlib import contextmanager,nullcontext
    from hostrun import cleanup
    from hostrun.agent_service import AgentService
    instance=prepare_instance(tmp_path);cleanup.initialize_layout(tmp_path,instance['instance_id'])
    service=AgentService(instance['home'],token='s')
    original=cleanup.lifecycle_lock
    entered=threading.Event();release=threading.Event();second_started=threading.Event();errors=[]
    @contextmanager
    def hold_first(path,*,exclusive=False):
        with original(path,exclusive=exclusive) as acquired:
            if threading.current_thread().name=='first-reader':
                entered.set();assert release.wait(5)
            yield acquired
    monkeypatch.setattr(cleanup,'lifecycle_lock',hold_first)
    def query(second=False):
        if second:second_started.set()
        try:assert service.list_tasks(token='s')==[]
        except BaseException as error:errors.append(error)
    first=threading.Thread(target=query,name='first-reader');second=threading.Thread(target=query,args=(True,),name='second-reader')
    with cleanup.instance_lock(instance['home']) if desktop_lease else nullcontext(True) as acquired:
        assert acquired
        first.start();assert entered.wait(5)
        second.start();assert second_started.wait(1);time.sleep(.15);release.set()
        first.join(5);second.join(5)
    assert not first.is_alive() and not second.is_alive()
    assert not errors,[repr(error) for error in errors]

def test_runtime_admission_readers_coexist_across_process_with_desktop_lease(tmp_path):
    import subprocess,sys,threading,time,json
    from hostrun import cleanup
    from hostrun.agent_service import AgentService
    instance=prepare_instance(tmp_path);cleanup.initialize_layout(tmp_path,instance['instance_id'])
    service=AgentService(instance['home'],token='s');errors=[]
    program='''
import sys,json
from pathlib import Path
from contextlib import contextmanager
from hostrun import cleanup
original=cleanup.lifecycle_lock
@contextmanager
def pause(path,*,exclusive=False):
 with original(path,exclusive=exclusive) as acquired:
  if str(path).endswith('.lock'):
   print('HELD',flush=True);sys.stdin.readline()
  yield acquired
cleanup.lifecycle_lock=pause
with cleanup.instance_lock(Path(sys.argv[1])) as acquired:print(json.dumps({'available':bool(acquired)}),flush=True)
'''
    with cleanup.instance_lock(instance['home']) as outer:
        assert outer
        child=subprocess.Popen([sys.executable,'-X','utf8','-c',program,str(instance['home'])],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        try:
            assert child.stdout.readline().strip()=='HELD'
            def query():
                try:assert service.list_tasks(token='s')==[]
                except BaseException as error:errors.append(error)
            thread=threading.Thread(target=query);thread.start();time.sleep(.15)
            child.stdin.write('\n');child.stdin.flush()
            thread.join(5);assert not thread.is_alive()
            output,error=child.communicate(timeout=5)
            assert child.returncode==0,error
            assert json.loads(output)['available']
            assert not errors,[repr(error) for error in errors]
        finally:
            if child.poll() is None:child.kill();child.wait()

@pytest.mark.parametrize('empty',[False,True])
def test_shared_runtime_gate_refuses_exclusive_native_peer(tmp_path,empty):
    import subprocess,sys,json
    from hostrun.cleanup import lifecycle_lock
    from common import file_lock
    gate=tmp_path/'native-peer.gate';gate.write_bytes(b'' if empty else b'\0')
    program='''
import sys,json
from pathlib import Path
from common import file_lock
try:
 with file_lock(Path(sys.argv[1]),blocking=False) as available:result={'available':bool(available)}
except OSError:result={'available':False}
print(json.dumps(result))
'''
    with lifecycle_lock(gate) as shared:
        assert shared
        result=subprocess.run([sys.executable,'-X','utf8','-c',program,str(gate)],capture_output=True,text=True,timeout=10)
        assert result.returncode==0,result.stderr
        assert json.loads(result.stdout)=={'available':False}
    with file_lock(gate,blocking=False) as exclusive:
        assert exclusive
        with lifecycle_lock(gate) as shared:assert not shared

def test_nested_native_leases_share_stable_overlapped_binding(tmp_path,monkeypatch):
    import ctypes
    from hostrun.cleanup import lifecycle_lock
    native=ctypes.WinDLL;kernel=native('kernel32',use_last_error=True)
    monkeypatch.setattr(ctypes,'WinDLL',lambda name,*a,**kw:kernel if name=='kernel32' else native(name,*a,**kw))
    with lifecycle_lock(tmp_path/'outer.lock') as outer:
        assert outer
        with lifecycle_lock(tmp_path/'inner.lock') as inner:assert inner
