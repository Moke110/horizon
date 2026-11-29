import {Button} from './gui/elements/Button';
import {createPortal} from 'react-dom';
import {PdfReader,type PdfInfo} from './PdfReader';
import React,{useState} from 'react';

export type Material={material_id:string;title:string;source:{source_id:string;kind:string;label:string;received_at:string};snapshot:{snapshot_id:string;content_hash:string;extraction_version:string;byte_length:number};summary:string|null};
export type MaterialSummary=Pick<Material,'material_id'|'title'>&{source:{label:string}};
type AcademicReceipt={supplied_material_id?:string;abstract_authorizations?:{task_id:string;request_id:string;abstract:string;limitation:string}[];identity:string;status:string;format:string;url:string;notice_type?:string|null;
 attempts:{stage:string;outcome:string;url?:string;http_status?:number}[];
 provenance:{request_id:string;task_id?:string;source:string;source_id:string;source_type?:string;related_dois?:string[];reference_ids:string[];reference_count?:number|null;cited_by_count?:number|null}[]};
export type MaterialPackage=Material&{original_text:string;version:number;archived?:boolean;web?:{status:string;url:string;reason?:string;anchors:{id:string;start:number;end:number}[];metadata:Record<string,string>};pdf?:PdfInfo;academic?:AcademicReceipt};
type DeletionImpact={material_id:string;version:number;content_hash:string;original_hash:string|null;references:{owner_id:string;content_hash:string}[];retrievals:string[];confirmation:string};
const webReasons:Record<string,string>={redirect_limit:'网页重定向次数过多',redirect_refused:'目标地址不符合公开页面要求',login_required:'需要登录',payment_required:'需要订阅或付费',access_denied:'来源拒绝访问',restricted_page:'来源要求登录或付费',not_html:'该链接不是 HTML 网页',no_article_body:'未发现可提取的正文',no_bounded_article_body:'正文为空或超过限制',fetch_failed:'网页获取失败',browser_unavailable:'动态页面浏览器未就绪',dynamic_capture_failed:'动态页面获取失败'};
const academicStage:Record<string,string>={native:'来源原生全文',openalex:'OpenAlex 开放位置',unpaywall:'Unpaywall 开放位置',openalex_open_location:'OpenAlex 正文链接',unpaywall_open_location:'Unpaywall 正文链接',landing:'落地页'};
const academicOutcome:Record<string,string>={received:'已取得',redirected:'重定向',unavailable:'不可用',body_not_verified:'未能验证正文',redirect_limit:'重定向次数过多',unconfigured:'来源未配置',no_open_location:'未发现开放位置',location_found:'找到开放位置',pdf_text_unavailable:'PDF 文本待获取'};
export function MaterialsPanel({selectedPackage,onCommand,detailHost}:{selectedPackage?:MaterialPackage|null;detailHost:HTMLDivElement|null;onCommand:(command:unknown)=>void}){
 const webText=React.useMemo(()=>selectedPackage?.web?Array.from(selectedPackage.original_text):[],[selectedPackage]);
 const [impact,setImpact]=useState<DeletionImpact|null>(null);
 React.useEffect(()=>{
  const unsubscribe=window.horizon.subscribe(e=>{
   if(e.kind==='material_deletion_impact')setImpact(e.data);
  });
  return unsubscribe;
 },[]);
 const materialId=selectedPackage?.material_id;
 const confirmation=impact?.material_id===materialId&&impact?.version===selectedPackage?.version?impact:null;
 return <>
 {selectedPackage&&detailHost&&createPortal(<article><h3>{selectedPackage.title}</h3>
 {selectedPackage.archived?<><p>已归档</p>
 <Button onClick={()=>onCommand({action:'materials_delete_impact',material_id:materialId})}>查看永久删除影响</Button>
 {confirmation&&<section aria-label="永久删除影响"><p>受影响的引用 {confirmation.references.length} 条</p>
 <ul>{confirmation.references.map(reference=><li key={reference.owner_id}>{reference.owner_id} · {reference.content_hash}</li>)}</ul>
 {confirmation.retrievals.length>0&&<p>关联检索 {confirmation.retrievals.join('、')}</p>}
 <p>当前快照 {confirmation.content_hash}</p>{confirmation.original_hash&&<p>原文件 {confirmation.original_hash}</p>}
 <Button onClick={()=>{onCommand({action:'materials_delete',material_id:materialId,confirmation:confirmation.confirmation});setImpact(null);}}>确认永久删除</Button>
 <Button onClick={()=>setImpact(null)}>取消</Button></section>}</>:<Button onClick={()=>onCommand({action:'materials_archive',material_id:materialId})}>归档资料</Button>}
 <section aria-label="来源身份"><h4>来源</h4><p>{selectedPackage.web?'网页来源':'用户输入'} · {selectedPackage.source.label}</p>{selectedPackage.source.received_at&&<p>登记时间：{selectedPackage.source.received_at}</p>}<p>来源 ID：{selectedPackage.source.source_id}</p>{selectedPackage.snapshot.snapshot_id&&<p>快照 ID：{selectedPackage.snapshot.snapshot_id}</p>}<p>SHA-256：{selectedPackage.snapshot.content_hash}</p><p>提取版本：{selectedPackage.snapshot.extraction_version}</p></section>
 {selectedPackage.web?<section><h4>网页正文快照</h4><p>{selectedPackage.web.url}</p>{selectedPackage.web.metadata.author&&<p>作者：{selectedPackage.web.metadata.author}</p>}{selectedPackage.web.metadata.date&&<p>发表日期：{selectedPackage.web.metadata.date}</p>}{selectedPackage.web.status==='unavailable'?<p role="alert">未取得正文：{webReasons[selectedPackage.web.reason||""]||selectedPackage.web.reason}</p>:selectedPackage.web.anchors.map(a=><p key={a.id} id={a.id}><strong>{a.id}</strong> {webText.slice(a.start,a.end).join('')}</p>)}</section>:selectedPackage.pdf?<PdfReader key={'pdf:'+selectedPackage.material_id} id={selectedPackage.material_id} info={selectedPackage.pdf} text={selectedPackage.original_text} version={selectedPackage.version} send={onCommand}/>:<section aria-label="资料原文"><h4>原文</h4><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{selectedPackage.original_text}</pre></section>}
 <section aria-label="生成摘要"><h4>生成摘要</h4><p>{selectedPackage.summary===null?'尚未生成摘要':selectedPackage.summary}</p></section></article>,detailHost)}
 </>;
}
