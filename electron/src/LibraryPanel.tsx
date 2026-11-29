import {useState} from 'react';
import {type ArchiveSource} from './ArchiveSourcesPanel';
import {assessmentDecisions,type ArchiveReport} from './ArchiveReportsPanel';
import {ModuleHeading} from './ModuleHeading';
import {ResultCard,ResultCards} from './ResultCards';
import {TestTag} from './TestCleanupPanel';
import {FixedSelect} from './gui/elements/ChoiceElements';
import {TextInput} from './gui/elements/FormElements';

export function LibraryPanel({sources,reports,openDocument,openReport,selectedDocument,selectedReport}:{
  sources:ArchiveSource[]; reports:ArchiveReport[];
  openDocument:(source:ArchiveSource)=>void; openReport:(id:string)=>void;
  selectedDocument?:string; selectedReport?:string;
}) {
  const [kind,setKind]=useState('all');
  const [query,setQuery]=useState('');
  const keyword=query.trim().normalize('NFKC').toLowerCase();
  const matches=(...fields:(string|null|undefined)[])=>
    fields.join(' ').normalize('NFKC').toLowerCase().includes(keyword);
  const documents=kind==='report'?[]:sources.filter(source=>source.sha256&&
    matches(source.title,source.summary,source.citation,source.source_id));
  const articles=kind==='document'?[]:reports.filter(report=>matches(report.title,report.summary,report.report_id));
  return <section className="library-panel" aria-label="资料库">
    <ModuleHeading title="资料库" icon="▱"/>
    <div className="library-search" role="search" aria-label="资料库搜索导航栏">
      <label>类型<FixedSelect aria-label="资料类型" value={kind} onChange={event=>setKind(event.target.value)}>
        <option value="all">全部</option><option value="document">文档</option><option value="report">报道</option>
      </FixedSelect></label>
      <TextInput type="search" aria-label="搜索资料库" placeholder="搜索资料库" value={query} onChange={event=>setQuery(event.target.value)}/>
    </div>
    {documents.length+articles.length===0?<p className="library-empty" role="status">没有匹配的资料。</p>:
      <ResultCards label="资料库结果">
        {documents.map(source=><ResultCard key={'document:'+source.source_id}
          title={<>{source.title} <TestTag tags={source.tags}/></>} summary={source.summary??''}
          status="文档" selected={selectedDocument===source.source_id} onOpen={()=>openDocument(source)}/>)}
        {articles.map(report=><ResultCard key={'report:'+report.report_id}
          title={report.title} summary={report.summary} status={'报道 · '+assessmentDecisions[report.assessment?.decision??report.status]}
          selected={selectedReport===report.report_id} onOpen={()=>openReport(report.report_id)}/>)}
      </ResultCards>}
  </section>;
}
