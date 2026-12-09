import {knowledgeText} from './knowledgeLabel';
import {useEffect, useId, useRef, useState} from 'react';
import {Button} from '../common/elements/Button';
import {MainPanelDialog} from '../common/elements/FormElements';

export type PediaRecord = {identity:string; name:string; path:string};

export function PediaCatalog({pedias,scope,onScope,send,onDelete}:{
  pedias:PediaRecord[];
  onDelete:(entry:PediaRecord)=>void;
  scope:string;
  onScope:(scope:string)=>void;
  send:(command:unknown)=>void;
}) {
  const menuId=useId();
  const optionsId=useId();
  const menu=useRef<HTMLDivElement>(null);
  const [open, setOpen] = useState(false);
  const [name, setName] = useState('');
  const [editing, setEditing] = useState<PediaRecord>();
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='pedia_catalog_saved' && saving){
      setOpen(false);
      setSaving(false);
    }
    if(event.kind==='pedia_catalog_error'){
      setError(event.data);
      setSaving(false);
    }
  }),[saving]);

  function showForm(entry?:PediaRecord){
    setEditing(entry);
    setName(entry?.name ?? '');
    setError('');
    setSaving(false);
    setOpen(true);
  }

  const createLabel = knowledgeText('新建知识库', 'New Knowledge collection');
  const allLabel = knowledgeText('所有知识库','All Knowledge collections');
  const renameLabel = knowledgeText('重命名知识库','Rename Knowledge collection');
  const selected = pedias.find(pedia=>pedia.identity===scope);
  const scopes = [{identity:'', name:allLabel},...pedias];
  return <>
    {pedias.length?<><Button type="button" className="pedia-scope-trigger" popoverTarget={menuId}>
      {scopes.find(pedia=>pedia.identity===scope)?.name ?? allLabel}
      <span className="disclosure-indicator" aria-hidden="true"/>
    </Button>
    <div id={menuId} ref={menu} popover="auto" className="pedia-scope-popup">
      {scopes.map(pedia=><Button key={pedia.identity} type="button" value={pedia.identity} aria-current={scope===pedia.identity}
        onClick={()=>{menu.current?.hidePopover();onScope(pedia.identity);if(pedia.identity)send({action:'pedia_check_registration',identity:pedia.identity});}}>{pedia.name}</Button>)}
      <Button type="button" className="pedia-create-collection" onClick={()=>{menu.current?.hidePopover();showForm();}}>{createLabel}</Button>
    </div></>:<Button type="button" className="pedia-scope-trigger" onClick={()=>showForm()}>{createLabel}</Button>}
    <Button type="button" className="pedia-options-trigger" aria-label="知识库选项" popoverTarget={optionsId}>…</Button>
    <div id={optionsId} popover="auto" className="pedia-options-popup">
      {selected ? <>
        <Button popoverTarget={optionsId} popoverTargetAction="hide" onClick={()=>showForm(selected)}>{renameLabel}</Button>
        <Button popoverTarget={optionsId} popoverTargetAction="hide" onClick={()=>send({action:'choose_pedia_merge',owner:selected.identity})}>合并知识库</Button>
        <Button popoverTarget={optionsId} popoverTargetAction="hide" onClick={()=>send({action:'pedia_open_location',owner:selected.identity})}>打开文件位置</Button>
        <Button popoverTarget={optionsId} popoverTargetAction="hide" onClick={()=>onDelete(selected)}>删除知识库</Button>
      </> : <p>目前未选中知识库，请创建(选择)一个知识库</p>}
    </div>
    {!open&&error&&<span role="alert">{error}</span>}
    {open&&<MainPanelDialog title={editing?renameLabel:createLabel}
      closeLabel={knowledgeText('关闭','Close')}
      saveLabel={knowledgeText('确认','Confirm')}
      saveDisabled={!name.trim()||saving}
      onCancel={()=>{if(!saving)setOpen(false);}}
      onSave={()=>{
        if(saving||!name.trim())return;
        setSaving(true);
        setError('');
        send(editing?{action:'pedia_rename',name,identity:editing.identity}:{action:'pedia_create',name,visibility:'private'});
      }}>
        <label>{knowledgeText('名称','Name')}<input autoFocus required value={name} onChange={event=>setName(event.target.value)}/></label>
        {error&&<p role="alert">{error}</p>}
    </MainPanelDialog>}
  </>;
}
