import React, {useEffect, useState} from 'react';
import {Button} from '../common/elements/Button';
import {UsedWritingPreferences,type FrontierChoice,type WritingPreference} from './EditorPreferences';

export type ReportVersion = {report_id:string; version:number; task_id:string; title:string};
type Claim = {kind:'source'|'inference'|'unknown'|'disagreement'|'known'; text:string; independent_source_count?:number; citations:{locator:string; excerpt:string; status?:string; title?:string}[]};
type Report = {report_id:string; version:number; task_id:string; title:string; claims:Claim[]; limitation?:string; sources?:{material_id:string; title:string; limitation?:string; repost?:boolean}[];
  context_versions?:{preferences?:WritingPreference[]; writing_frontier_id?:string};
  gaps?:{material_id?:string; reason:string; source?:string; detail?:string}[]};
type Citation = {segment?:string; status:string; segment_truncated?:boolean; next_offset?:number|null};

export function EditorReportView({entry,frontiers}:{entry:ReportVersion;frontiers:FrontierChoice[]}) {
  const [report,setReport]=useState<Report|null>(null);
  const [citation,setCitation]=useState<Citation|null>(null);
  const [snapshot,setSnapshot]=useState<{claimIndex:number;citationIndex:number}|null>(null);
  const send=window.horizon.send;
  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
      if (event.data?.report_id!==entry.report_id || event.data.version!==entry.version) return;
      if (event.kind==='report_view' && event.data.task_id===entry.task_id) setReport(event.data);
      if (event.kind==='report_citation') setCitation(event.data.citation);
    });
    send({action:'report_open',task_id:entry.task_id,report_id:entry.report_id,version:entry.version});
    return unsubscribe;
  },[entry,send]);
  if (!report) return null;
  return <article aria-label="报道正文">
      <h2>{report.title} · v{report.version}</h2>
      <UsedWritingPreferences rows={report.context_versions?.preferences||[]} frontiers={frontiers}/>
      {report.limitation && <p>{report.limitation}</p>}
      {report.sources && <ul aria-label="资料范围">{report.sources.map(source=>
        <li key={source.material_id}>{source.title}{source.repost && '（转载，不计独立证据）'} {source.limitation}</li>)}</ul>}
      {Boolean(report.gaps?.length) && <ul aria-label="覆盖缺口">{report.gaps?.map((gap,index)=>
        <li key={index}>{gap.source ? gap.source + ' · ' : ''}{gap.detail ||
          (gap.reason==='unavailable' ? '选中的资料无可读正文或摘要授权' : '还有检索范围未覆盖')}</li>)}</ul>}
      {report.claims.map((claim, claimIndex)=><section key={claimIndex}>
        <p><strong>{{source:'来源结论', inference:'综合推断', unknown:'未知或争议', disagreement:'来源分歧', known:'已知背景'}[claim.kind]}</strong> {claim.text}{claim.independent_source_count!=null && claim.citations.length>0 &&
          <small> · {claim.independent_source_count} 份独立证据</small>}</p>
        {claim.citations.map((ref, citationIndex)=><React.Fragment key={citationIndex}>
          <Button onClick={()=>{
            setSnapshot(null);
            send({action:'report_citation', task_id:report.task_id, report_id:report.report_id, version:report.version, claim_index:claimIndex, citation_index:citationIndex});
          }}>{report.sources && ref.title ? ref.title + ' · ' : ''}{ref.locator} · {ref.excerpt}</Button>
          {ref.status!=='abstract' && <Button onClick={()=>{
            setSnapshot({claimIndex,citationIndex});
            send({action:'report_citation', task_id:report.task_id, report_id:report.report_id, version:report.version, claim_index:claimIndex,
                  citation_index:citationIndex, snapshot_offset:0});
          }}>打开原文快照</Button>}
        </React.Fragment>)}
      </section>)}
      {citation && <blockquote>{citation.status==='removed'?'原快照已永久移除。':citation.status==='unavailable'?'该摘要授权已不可用。':citation.segment}
        {citation.segment_truncated && '…'}
      </blockquote>}
      {snapshot && citation?.next_offset != null && <Button onClick={()=>send({action:'report_citation', task_id:report.task_id,
        report_id:report.report_id, version:report.version, claim_index:snapshot.claimIndex, citation_index:snapshot.citationIndex,
        snapshot_offset:citation.next_offset,
      })}>下一段原文</Button>}
    </article>;
}
