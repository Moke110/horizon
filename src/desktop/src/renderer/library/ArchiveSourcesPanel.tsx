import {Collapsible} from '../common/elements/Collapsible';
import {Button} from '../common/elements/Button';
import React from 'react';
import {renderLocalHtml} from './LocalHtml';
import {PdfReader} from './PdfReader';

export type ArchiveSource={
  tags?:string[];
  horizon_id?:string;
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
      <dt>Horizon ID</dt><dd>{document.horizon_id??document.source_id}</dd>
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
