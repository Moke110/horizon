import {useEffect, useRef, useState} from 'react';
import {Button} from './common/elements/Button';
import {MainPanelDialog, TextInput} from './common/elements/FormElements';
import type {PediaRecord} from './encyclopedia/PediaCatalog';

export function CreateWorkspaceDialog({pedias, send, onCancel, onCreated}: {
  pedias: PediaRecord[];
  send: (command: unknown) => void;
  onCancel: () => void;
  onCreated: () => void;
}) {
  const [name, setName] = useState('');
  const [directory, setDirectory] = useState('');
  const [pediaDirectory, setPediaDirectory] = useState('');
  const [createPedia, setCreatePedia] = useState(false);
  const [activeIds, setActiveIds] = useState<string[]>([]);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const operation = useRef('');
  const picker = useRef<{id: string; target: 'workspace' | 'pedia'} | null>(null);

  useEffect(() => window.horizon.subscribe(event => {
    if (event.kind === 'workspace_directory_result' && picker.current?.id === event.data.id) {
      const target = picker.current?.target;
      picker.current = null;
      if (event.data.error) setError(event.data.error);
      else if (event.data.path) {
        if (target === 'workspace') setDirectory(event.data.path);
        else setPediaDirectory(event.data.path);
      }
    }
    if (event.kind === 'workspace_created' && event.data === operation.current) onCreated();
    if (event.kind === 'command_error' && event.data.operation_id === operation.current) {
      setError(event.data.message);
      setSaving(false);
    }
  }), [onCreated]);

  function choose(target: 'workspace' | 'pedia') {
    const id = crypto.randomUUID();
    picker.current = {id, target};
    setError('');
    send({action: 'choose_workspace_directory', id});
  }

  const valid = Boolean(name.trim() && directory && (!createPedia || pediaDirectory));
  return <MainPanelDialog title="新建工作区" saveLabel="确认"
    onCancel={() => { if (!saving) onCancel(); }} saveDisabled={!valid || saving}
    onSave={() => {
      if (!valid || saving) return;
      setSaving(true);
      setError('');
      operation.current = crypto.randomUUID();
      send({action: 'create_workspace', operation_id: operation.current, name, path: directory,
        active_pedia_ids: activeIds, pedia_path: createPedia ? pediaDirectory : undefined});
    }}>
    <label>名称<TextInput required autoFocus value={name} disabled={saving}
      onChange={event => setName(event.target.value)}/></label>
    <Button type="button" disabled={saving} onClick={() => choose('workspace')}>选择工作区目录</Button>
    {directory && <p>{directory}</p>}
    {pedias.length > 0 && <fieldset disabled={saving}>
      <legend>激活知识库</legend>
      {pedias.map(pedia => <label key={pedia.identity}>
        <span><input type="checkbox" checked={activeIds.includes(pedia.identity)}
          onChange={event => {
            const {checked} = event.target;
            setActiveIds(ids => checked ? [...ids, pedia.identity] : ids.filter(id => id !== pedia.identity));
          }}/>{' '}{pedia.name}</span>
      </label>)}
    </fieldset>}
    <label><span><input type="checkbox" checked={createPedia} disabled={saving}
      onChange={event => setCreatePedia(event.target.checked)}/>{' '}新建同名知识库</span></label>
    {createPedia && <>
      <Button type="button" disabled={saving} onClick={() => choose('pedia')}>选择知识库存储目录</Button>
      {pediaDirectory && <p>{pediaDirectory}</p>}
    </>}
    {error && <p role="alert">{error}</p>}
  </MainPanelDialog>;
}
