import {SectionHeading} from "../common/SectionHeading";
import {HeaderMenu} from '../common/elements/HeaderMenu';
import {useEffect, useLayoutEffect, useRef, useState} from 'react';
import {ReferenceCodes, type ReferenceCode} from '../settings/ReferenceCodes';
import type {FrontierSummary} from '../encyclopedia/KnowledgePanel';
import {ModuleHeading} from '../common/ModuleHeading';
import {editableBody, renderLocalHtml, editedDocument} from './LocalHtml';
import {Button} from '../common/elements/Button';
import {FixedSelect} from '../common/elements/ChoiceElements';
import {TextInput, MultilineInput} from '../common/elements/FormElements';

export type ReferenceSummary = {reference_id:string; title:string; summary:string; version:number};
type DocumentDraft = {reference_id?:string; version?:number; title:string; summary:string; html:string};

function DocumentEditor({initial, save, cancel, busy}:{initial:DocumentDraft; save:(doc:DocumentDraft)=>void; cancel:()=>void; busy:boolean}) {
  const editor = useRef<HTMLDivElement>(null);
  const changed = useRef(false);
  useLayoutEffect(()=>{
    if(editor.current) editor.current.replaceChildren(editableBody(initial.html));
    changed.current=false;
  },[initial]);
  return <form className="library-intake" aria-label="编辑参照文档" onSubmit={event=>{
    event.preventDefault();
    const body = editor.current!;
    if(!body.textContent?.trim() && !body.querySelector('img')) {body.focus();return;}
    const fields=new FormData(event.currentTarget);
    save({...initial,title:String(fields.get('title')),summary:String(fields.get('summary')),
      html:changed.current?editedDocument(initial.html,body):initial.html});
  }}>
    <label>标题<TextInput name="title" required defaultValue={initial.title}/></label>
    <label>摘要<MultilineInput name="summary" required defaultValue={initial.summary}/></label>
    <div role="group" aria-label="正文格式">{[['bold','粗体'],['italic','斜体'],['insertUnorderedList','项目列表']].map(([command,label])=>
      <Button key={command} type="button" onMouseDown={event=>event.preventDefault()} onClick={()=>{
        editor.current?.focus();document.execCommand(command);
      }}>{label}</Button>)}</div>
    <div aria-label="正文" role="textbox" aria-multiline="true" contentEditable={!busy} ref={editor}
      className="gui-text reference-editor" onInput={()=>{changed.current=true;}} onDrop={event=>event.preventDefault()}
      onPaste={event=>{
        event.preventDefault();
        const rich=event.clipboardData.getData('text/html');
        if(rich){
          const container=document.createElement('div');
          container.append(editableBody(rich));
          document.execCommand('insertHTML',false,container.innerHTML);
        }else document.execCommand('insertText',false,event.clipboardData.getData('text/plain'));
      }}/>
    <div><Button type="button" disabled={busy} onClick={cancel}>取消</Button>
      <Button variant="primary" type="submit" disabled={busy}>保存</Button></div>
  </form>;
}

export function WritingReferencePanel({docs,codes,frontiers}:{docs:ReferenceSummary[];codes:ReferenceCode[];frontiers:FrontierSummary[]}) {
  const [createRequest,setCreateRequest]=useState(0);
  const [draft,setDraft]=useState<DocumentDraft|null>(null);
  const [view,setView]=useState<DocumentDraft|null>(null);
  const [removing,setRemoving]=useState<ReferenceSummary|null>(null);
  const [busy,setBusy]=useState(false);
  const [error,setError]=useState('');
  const pending=useRef<{id:string;edit:boolean}|null>(null);
  function reset(){
    setDraft(null);setView(null);setRemoving(null);setError('');setBusy(false);pending.current=null;
  }
  function request(action:string,fields:Record<string,unknown>,edit=false){
    if(pending.current)return;
    const operation_id=crypto.randomUUID();
    pending.current={id:operation_id,edit};setBusy(true);setError('');
    window.horizon.send({action,operation_id,...fields});
  }
  useEffect(()=>window.horizon.subscribe(event=>{
    const operation=pending.current;
    if(!operation || event.data?.operation_id!==operation.id)return;
    if(event.kind==='command_error'){setError(event.data.message);}
    else if(event.kind==='reference_doc'){
      reset();
      if(operation.edit)setDraft(event.data.document);
      else setView(event.data.document);
    }else if(event.kind==='reference_doc_saved')reset();
    else return;
    pending.current=null;setBusy(false);
  }),[]);
  return <section aria-label="写作参考" className="library-panel">
    <ModuleHeading title="写作参考" icon="writing-reference"><HeaderMenu label="添加参照">
      <Button disabled={busy} onClick={()=>{reset();setDraft({title:'',summary:'',html:''});}}>新增参照文档</Button>
      <Button onClick={()=>setCreateRequest(value=>value+1)}>新增参照要求</Button>
    </HeaderMenu></ModuleHeading>
    <section className="tracked-section" aria-label="参照文档"><SectionHeading title="参照文档"/>
    {error&&<p role="alert">{error}</p>}
    {draft&&<DocumentEditor initial={draft} key={draft.reference_id||draft.title} busy={busy} save={doc=>
      request('reference_doc_save',{fields:{title:doc.title,summary:doc.summary,html:doc.html,
        reference_id:doc.reference_id,expected_version:doc.version}})} cancel={reset}/>}
    {removing&&<div role="alertdialog" aria-label="删除参照文档"><p>删除「{removing.title}」？</p>
      <Button disabled={busy} onClick={reset}>取消</Button>
      <Button disabled={busy} onClick={()=>request('reference_doc_delete',{fields:{reference_id:removing.reference_id,
        expected_version:removing.version}})}>确认删除</Button></div>}
    {!docs.length&&<p>尚无参照文档</p>}
    <ul aria-label="参照文档">{docs.map(row=><li key={row.reference_id}>
      <Button disabled={busy} onClick={()=>request('reference_doc_open',{reference_id:row.reference_id})}>{row.title}</Button>
      <p>{row.summary}</p>
      <Button disabled={busy} aria-label={'编辑 '+row.title} onClick={()=>request('reference_doc_open',{reference_id:row.reference_id},true)}>编辑</Button>
      <Button disabled={busy} aria-label={'删除 '+row.title} onClick={()=>{reset();setRemoving(row);}}>删除</Button>
    </li>)}</ul>
    {view&&<article aria-label="参照文档正文" className="local-html"><h3>{view.title}</h3>{renderLocalHtml(view.html)}</article>}
    </section>
    <ReferenceCodes createRequest={createRequest} codes={codes} frontiers={frontiers}/>
  </section>;
}
