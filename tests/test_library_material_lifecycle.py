import base64


from library.archive.library_materials import MaterialsService


def test_pdf_edits_retain_the_cited_version_and_older_operation_snapshots(tmp_path):
    token = 'desktop'
    service = MaterialsService(tmp_path, token=token)
    result = service.register_pdf(dict(schema_version=1, operation_id='pdf', title='Scanned',
        source_label='User PDF', pdf_base64=base64.b64encode(b'%PDF-1.7\ninvalid').decode()), token=token)
    mid = result['material_id']
    original = service.resolve_pdf(dict(schema_version=1, operation_id='first-text', material_id=mid,
        expected_version=1, action='supplement', text='First readable version'), token=token)
    service.register_reference(mid, 'report:v1', original['snapshot']['content_hash'], token=token)
    service.resolve_pdf(dict(schema_version=1, operation_id='second-text', material_id=mid,
        expected_version=2, action='supplement', text='Second readable version'), token=token)
    assert service.resolve_reference(mid, 'report:v1', token=token)['original_text'] == 'First readable version'
    assert service.get_package(mid, token=token)['original_text'] == 'Second readable version'
