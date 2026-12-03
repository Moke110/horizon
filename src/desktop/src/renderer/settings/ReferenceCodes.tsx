import {SectionHeading} from "../common/SectionHeading";
import {useEffect, useRef, useState} from 'react';
import type {FrontierSummary} from '../encyclopedia/KnowledgePanel';
import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';
import {MultilineInput} from '../common/elements/FormElements';

export type ReferenceCode={reference_id:string; text:string; frontier_id:string|null; version:number; scope_disconnected?:boolean};

export function ReferenceCodes({codes,frontiers,createRequest=0}:{createRequest?:number;codes:ReferenceCode[]; frontiers:FrontierSummary[]}) {
  const [editing,setEditing]=useState<ReferenceCode|'new'|null>(null);
  const [removing,setRemoving]=useState<ReferenceCode|null>(null);
  const [busy,setBusy]=useState(false);
  const [scope,setScope]=useState('');
  const [error,setError]=useState('');
  const pending=useRef<string|null>(null);
  const edit=editing && editing!=='new'?editing:null;
  const scopeName=(identity:string|null)=>identity
    ? frontiers.find(row=>row.frontier_id===identity)?.question || identity : '全部报道';
  function close(){setEditing(null);setRemoving(null);setError('');}
  function change(action:string,fields:Record<string,unknown>){
    if(pending.current)return;
    pending.current=crypto.randomUUID();setBusy(true);setError('');
    window.horizon.send({action,operation_id:pending.current,fields});
  }
  useEffect(()=>window.horizon.subscribe(event=>{
    if(!pending.current || event.data?.operation_id!==pending.current)return;
    if(event.kind==='reference_code_saved')close();
    else if(event.kind==='command_error')setError(event.data.message);
    else return;
    pending.current=null;setBusy(false);
  }),[]);
  const lastCreate=useRef(createRequest);
  useEffect(()=>{
    if(createRequest!==lastCreate.current&&!pending.current){
      close();setScope('');setEditing('new');
    }
    lastCreate.current=createRequest;
  },[createRequest]);
  return <section className="tracked-section" aria-label="参照要求"><SectionHeading title="参照要求"/>
    {editing&&<form key={edit?.reference_id||'new'} aria-label="编辑参照要求" className="library-intake" onSubmit={event=>{
      event.preventDefault();
      if(edit?.scope_disconnected && scope===edit.frontier_id){
        setError('来源库未连接，请重新选择适用范围。');
        return;
      }
      if(scope && !frontiers.some(row=>row.frontier_id===scope && row.status!=='deleted')){
        setError('此前沿已删除，请重新选择适用范围。');
        return;
      }
      const data=new FormData(event.currentTarget);
      change('reference_code_save',{text:data.get('text'),frontier_id:scope||null,
        reference_id:edit?.reference_id,expected_version:edit?.version});
    }}>
      <label>要求内容<MultilineInput name="text" defaultValue={edit?.text} required/></label>
      <label>适用范围<FixedSelect name="scope" value={scope} onChange={event=>setScope(event.target.value)}>
        <option value="">全部报道</option>{frontiers.filter(row=>row.status!=='deleted' && (!edit?.scope_disconnected||row.frontier_id!==edit.frontier_id)).map(row=>
          <option key={row.frontier_id} value={row.frontier_id}>{row.question}</option>)}
        {edit?.frontier_id && (edit.scope_disconnected||!frontiers.some(row=>row.frontier_id===edit.frontier_id && row.status!=='deleted')) &&
          <option disabled value={edit.frontier_id}>{edit.scope_disconnected?'来源库未连接':scopeName(edit.frontier_id)+'（已删除）'}</option>}
      </FixedSelect></label>
      <div><Button type="button" disabled={busy} onClick={close}>取消</Button>
        <Button variant="primary" type="submit" disabled={busy}>保存</Button></div>
    </form>}
    {error&&<p role="alert">{error}</p>}
    {removing&&<div role="alertdialog" aria-label="删除参照要求">
      <p>删除「{removing.text}」（{removing.scope_disconnected?'来源库未连接':scopeName(removing.frontier_id)}）？</p>
      <Button disabled={busy} onClick={close}>取消</Button>
      <Button disabled={busy} onClick={()=>change('reference_code_delete',{
        reference_id:removing.reference_id,expected_version:removing.version})}>确认删除</Button>
    </div>}
    {!codes.length&&<p>尚无参照要求</p>}
    <ul aria-label="参照要求列表">{codes.map(code=><li key={code.reference_id}>
      <p style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{code.text}</p>
      <span>{code.scope_disconnected?'来源库未连接':scopeName(code.frontier_id)}</span>
      <Button disabled={busy} aria-label={'编辑 '+code.text} onClick={()=>{close();setScope(code.frontier_id||'');setEditing(code);}}>编辑</Button>
      <Button disabled={busy} aria-label={'删除 '+code.text} onClick={()=>{close();setRemoving(code);}}>删除</Button>
    </li>)}</ul>
  </section>;
}
