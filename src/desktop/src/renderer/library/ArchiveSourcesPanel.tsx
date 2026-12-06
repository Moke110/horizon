import {Button} from '../common/elements/Button';
import React from 'react';
import {renderLocalHtml} from './LocalHtml';
import {PdfReader} from './PdfReader';

export type ArchiveSource={
  tags?:string[];
  horizon_id?:string;
  source_kind?:"web"|"text";
  content?:string;
  local_path?:string;
  file_missing?:boolean;
  judgment?:"trusted"|"questionable"|"retired";
  source_id:string;
  title:string;
  label:string;
  url:string|null;
  last_accessible?:boolean;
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
  const [address,setAddress]=React.useState(document.url??'');
  const mediaType=document.media_type??'';
  let preview:React.ReactNode=null;
  if(available && mediaType==='application/pdf'){
    preview=<PdfReader key={document.source_id} id={document.source_id} send={send}/>;
  }else if(original && mediaType.startsWith('image/')){
    preview=<img src={`data:${mediaType};base64,${original}`} alt={document.title}/>;
  }else if(original){
    const raw=Uint8Array.from(atob(original),character=>character.charCodeAt(0));
    const decoded=new TextDecoder().decode(raw);
    preview=mediaType==="text/plain"?<pre>{decoded}</pre>:renderLocalHtml(decoded);
  }
  return <section aria-label="文档条目">
    <p>{document.summary}</p>
    {document.url && <label>网址<input type="url" value={address} onChange={event=>setAddress(event.target.value)}/></label>}
    {document.url && address!==document.url && <Button type="button" onClick={()=>send({
      action:'source_update',operation_id:crypto.randomUUID(),source_id:document.source_id,
      expected_version:document.version,url:address,
    })}>保存网址</Button>}
    {document.url && <a href={document.url} onClick={event => {
      event.preventDefault();
      send({action:'source_check_address',source_id:document.source_id});
      send({action:'open_source_url',url:document.url});
    }}>{document.url}</a>}
    {document.url && <p role="status">上次检查：{document.last_accessible===undefined?'尚未检查':document.last_accessible?'可访问':'不可访问'}</p>}
    {available && document.local_path && <Button type="button" onClick={()=>send({action:'choose_archive_restore',
      source_id:document.source_id,expected_version:document.version})}>选择原文件</Button>}
    {document.local_path && <p>原文件：{document.local_path}</p>}
    {available?<article className="local-html" aria-label="文档原文">{preview}</article>:<>
      <p role="status">文件丢失 · NA</p>
      <Button type="button" onClick={()=>send({action:'choose_archive_restore',source_id:document.source_id,
        expected_version:document.version})}>选择原文恢复访问</Button>
    </>}
  </section>;
});
