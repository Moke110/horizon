import {knowledgeText} from './knowledgeLabel';
import {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';

export type PediaRecord = {identity:string; name:string; path:string};

export function PediaCatalog({send}:{
  send:(command:unknown)=>void;
}) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [path, setPath] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='library_directory_selected' && event.data.kind==='pedia-create'){
      setPath(event.data.path);
    }
    if(event.kind==='pedia_catalog_error'){
      setError(event.data);
      setSaving(false);
    }
    if(event.kind==='library_location_error' && open) setError(event.data);
  }),[open]);

  function showForm(){
    setName('');
    setPath('');
    setError('');
    setSaving(false);
    setOpen(true);
  }

  const createLabel = knowledgeText('新建知识库', 'New Knowledge collection');
  return <>
    <Button onClick={showForm}>{createLabel}</Button>
    {!open&&error&&<span role="alert">{error}</span>}
    {open&&<dialog className="modal" aria-label={createLabel} ref={node=>{if(node&&!node.open)node.showModal();}}
      onCancel={event=>{event.preventDefault();if(!saving)setOpen(false);}}>
      <form onSubmit={event=>{
        event.preventDefault();
        setSaving(true);
        setError('');
        send({action:'pedia_create',name,path,visibility:'private'});
      }}>
        <h2>{createLabel}</h2>
        <label>{knowledgeText('名称','Name')}<input autoFocus required value={name} onChange={event=>setName(event.target.value)}/></label>
        <label>存储<FixedSelect value="local" aria-label="存储"><option value="local">本地</option></FixedSelect></label>
        <Button type="button" onClick={()=>send({action:'choose_library_directory',kind:'pedia-create'})}>{knowledgeText('选择文件夹','Choose folder')}</Button>
        {path&&<p>{path}</p>}
        <label>私密性<FixedSelect value="private" aria-label="私密性">
          <option value="public" disabled>公开</option>
          <option value="private">私人</option>
        </FixedSelect></label>
        {error&&<p role="alert">{error}</p>}
        <div className="workspace-remove-actions">
          <Button type="button" disabled={saving} onClick={()=>setOpen(false)}>取消</Button>
          <Button type="submit" disabled={!name.trim()||!path||saving}>确认</Button>
        </div>
      </form>
    </dialog>}
  </>;
}
