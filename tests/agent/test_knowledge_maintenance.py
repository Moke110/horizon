from hostrun.desktop_services.knowledge_maintenance import scan_materials, maintenance_commands


def test_maintenance_commands_match_only_at_token_boundaries():
    assert maintenance_commands('目标库\n/update-term 本周材料') == ['update-term']
    assert maintenance_commands('/update-term /update-term-old https://example.test/update-term') == ['update-term']
    assert maintenance_commands('/update-term /update-term') == ['update-term']
    assert maintenance_commands('ordinary text') == []


def test_workspace_scan_reads_nested_material_and_excludes_private_directories(tmp_path):
    for directory in ('incoming/nested', '.horizon', 'tmp'):
        (tmp_path / directory).mkdir(parents=True)
        (tmp_path / directory / 'terms.txt').write_text('材料', encoding='utf8')
    (tmp_path / 'incoming' / 'broken.txt').write_bytes(b'\xff')

    materials, omitted = scan_materials(tmp_path, tmp_path, formal=True)

    assert materials == [{'path': 'incoming/nested/terms.txt', 'text': '材料'}]
    assert omitted == ['incoming/broken.txt']
