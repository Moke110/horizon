import {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';

export type PediaRecord = {identity:string; name:string; path:string};

export function PediaCatalog({pedias, identity, send}:{
  pedias:PediaRecord[];
  identity?:string;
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

  return <>
    {!!pedias.length&&<FixedSelect aria-label="浏览百科" value={pedias.some(pedia=>pedia.identity===identity)?identity:''} onChange={event=>{
      setError('');
      send({action:'pedia_browse',identity:event.target.value});
    }}>
      <option value="" disabled>请选择可用的百科</option>
      {pedias.map(pedia=><option key={pedia.identity} value={pedia.identity}>{pedia.name}</option>)}
    </FixedSelect>}
    <Button onClick={showForm}>新建百科</Button>
    {!open&&error&&<span role="alert">{error}</span>}
    {open&&<dialog className="modal" aria-label="新建百科" ref={node=>{if(node&&!node.open)node.showModal();}}
      onCancel={event=>{event.preventDefault();if(!saving)setOpen(false);}}>
      <form onSubmit={event=>{
        event.preventDefault();
        setSaving(true);
        setError('');
        send({action:'pedia_create',name,path,visibility:'private'});
      }}>
        <h2>新建百科</h2>
        <label>名称<input autoFocus required value={name} onChange={event=>setName(event.target.value)}/></label>
        <label>存储<FixedSelect value="local" aria-label="存储"><option value="local">本地</option></FixedSelect></label>
        <Button type="button" onClick={()=>send({action:'choose_library_directory',kind:'pedia-create'})}>选择文件夹</Button>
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
