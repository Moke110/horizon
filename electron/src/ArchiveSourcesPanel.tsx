import {Collapsible} from './gui/elements/Collapsible';
import {ModuleHeading} from './ModuleHeading';
import {Button} from './gui/elements/Button';
import {MultilineInput,TextInput} from './gui/elements/FormElements';
import {TestTag} from './TestCleanupPanel';
import React,{useState} from 'react';
import {renderLocalHtml} from './LocalHtml';
import {PdfReader} from './PdfReader';

export type ArchiveSource={
  tags?:string[];
  source_id:string;
  title:string;
  label:string;
  url:string|null;
  material_id:string|null;
  version:number;
  summary?:string;
  citation?:string|null;
  sha256?:string;
  file_path?:string|null;
  media_type?:string|null;
};

export type ArchiveDocument={document:ArchiveSource;available:boolean;original:string|null};

export const ArchiveDocumentView=React.memo(function ArchiveDocumentView({entry,send}:{entry:ArchiveDocument;send:(command:unknown)=>void}){
  const {document,available,original}=entry;
  const mediaType=document.media_type??'';
  let preview:React.ReactNode=null;
  if(available && mediaType==='application/pdf'){
    preview=<PdfReader key={document.source_id} id={document.source_id} send={send}/>;
  }else if(original && mediaType.startsWith('image/')){
    preview=<img src={`data:${mediaType};base64,${original}`} alt={document.title}/>;
  }else if(original){
    const raw=Uint8Array.from(atob(original),character=>character.charCodeAt(0));
    preview=renderLocalHtml(new TextDecoder().decode(raw));
  }
  return <section aria-label="文档条目">
    <h3>{document.title}</h3>
    <p>{document.summary}</p>
    <Collapsible title="条目信息"><dl style={{overflowWrap:'anywhere'}}>
      <dt>文档 ID</dt><dd>{document.source_id}</dd>
      <dt>SHA-256</dt><dd>{document.sha256}</dd>
      {document.file_path&&<><dt>文件地址</dt><dd>{document.file_path}</dd></>}
      {document.citation&&<><dt>学术引用</dt><dd>{document.citation}</dd></>}
    </dl></Collapsible>
    {available?<article className="local-html" aria-label="文档原文">{preview}</article>:<>
      <p role="status">原文不可用</p>
      <Button type="button" onClick={()=>send({action:'choose_archive_restore',source_id:document.source_id,
        expected_version:document.version})}>选择原文恢复访问</Button>
    </>}
  </section>;
});

export function ArchiveSourcesPanel({sources,onOpen,send}:{
  sources:ArchiveSource[];
  onOpen:(source:ArchiveSource)=>void;
  send:(command:unknown)=>void;
}){
  const [editing,setEditing]=useState<ArchiveSource|null>(null);
  const [creating,setCreating]=useState(false);
  const [importing,setImporting]=useState(false);
  const [importError,setImportError]=useState('');
  const close=()=>{setEditing(null);setCreating(false);setImporting(false);setImportError('');};
  return <section className="archive-sources" aria-label="资料库来源">
    <ModuleHeading title="资料库" icon={null}/>
    <Button type="button" onClick={()=>{close();setCreating(true);}}>登记文档</Button>
    <Button type="button" onClick={()=>{close();setImporting(true);}}>导入离线文档</Button>
    {importing&&<form onSubmit={event=>{
      event.preventDefault();
      const raw=new FormData(event.currentTarget).get('document');
      try{
        const document=JSON.parse(typeof raw==='string'?raw:'');
        send({action:'source_import',operation_id:crypto.randomUUID(),document});
        close();
      }catch{setImportError('请输入有效的文档条目 JSON。');}
    }}>
      <label>文档条目 JSON<MultilineInput name="document" required maxLength={10000}
        placeholder={'{"source_id":"d-…","sha256":"…","title":"…","summary":"…"}'}/></label>
      {importError&&<p role="alert">{importError}</p>}
      <Button type="submit">提交审核</Button>
      <Button type="button" onClick={close}>取消</Button>
    </form>}
    {(editing||creating)&&<form key={editing?.source_id??'new-source'} onSubmit={event=>{
      event.preventDefault();
      const form=new FormData(event.currentTarget);
      if(editing){
        send({action:'source_update',operation_id:crypto.randomUUID(),source_id:editing.source_id,
          expected_version:editing.version,title:form.get('title'),label:form.get('label')});
      }else{
        send({action:'choose_archive_source',title:form.get('title'),summary:form.get('summary'),
          citation:form.get('citation')||null});
      }
      close();
    }}>
      <label>标题<TextInput name="title" required maxLength={500} defaultValue={editing?.title}/></label>
      {editing?<label>来源说明<TextInput name="label" required maxLength={2000} defaultValue={editing.label}/></label>:<>
        <label>简介<TextInput name="summary" required maxLength={2000}/></label>
        <label>学术引用<TextInput name="citation" maxLength={2000}/></label>
      </>}
      <Button type="submit">{editing?'提交审核':'选择原文并提交审核'}</Button>
      <Button type="button" onClick={close}>取消</Button>
    </form>}
    {sources.length===0?<p>尚无来源。</p>:<ul>
      {sources.map(source=><li key={source.source_id}>
        <Button type="button" onClick={()=>onOpen(source)}>{source.title} <TestTag tags={source.tags}/> · {source.sha256?'打开文档':'打开原文'}</Button>
        <span>{source.label}</span>
        {!source.sha256&&<Button type="button" onClick={()=>{close();setEditing(source);}}>编辑</Button>}
        <Button type="button" onClick={()=>send({action:'source_delete',operation_id:crypto.randomUUID(),
          source_id:source.source_id,expected_version:source.version})}>删除来源</Button>
      </li>)}
    </ul>}
  </section>;
}
