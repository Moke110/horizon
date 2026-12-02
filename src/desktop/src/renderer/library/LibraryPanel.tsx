import {useEffect,useState} from 'react';
import {type ArchiveSource} from './ArchiveSourcesPanel';
import {assessmentDecisions,type ArchiveReport} from './ArchiveReportsPanel';
import {ModuleHeading} from '../common/ModuleHeading';
import type {ReportVersion} from './EditorReports';
import {ResultCard,ResultCards} from '../common/ResultCards';
import {TestTag} from './TestCleanupPanel';
import {Button} from '../common/elements/Button';
import {MultilineInput,TextInput} from '../common/elements/FormElements';

export function LibraryPanel({sources,reports,openDocument,openReport,openVersion,selectedVersion,selectedDocument,selectedReport}:{
  sources:ArchiveSource[]; reports:ArchiveReport[];
  openDocument:(source:ArchiveSource)=>void; openReport:(id:string)=>void;
  openVersion:(version:ReportVersion)=>void; selectedVersion?:ReportVersion|null;
  selectedDocument?:string; selectedReport?:string;
}) {
  const [versions,setVersions]=useState<ReportVersion[]>([]);
  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
      if (event.kind==='report_versions') setVersions(event.data);
    });
    window.horizon.send({action:'report_versions'});
    return unsubscribe;
  },[]);
  const [selection,setSelection]=useState<{selectionId:string;fileName:string;filePath:string}|null>(null);
  const [intakeError,setIntakeError]=useState('');
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='document_intake_error')setIntakeError(event.data);
    if(event.kind==='document_selected'){setIntakeError('');setSelection(event.data);}
  }),[]);
  useEffect(()=>()=>{
    if(selection)window.horizon.send({action:'discard_document_selection',selectionId:selection.selectionId});
  },[selection]);
  const [query,setQuery]=useState('');
  const keyword=query.trim().normalize('NFKC').toLowerCase();
  const matches=(...fields:(string|null|undefined)[])=>
    fields.join(' ').normalize('NFKC').toLowerCase().includes(keyword);
  const documents=sources.filter(source=>source.sha256&&
    matches(source.title,source.summary,source.citation,source.source_id,source.horizon_id));
  const articles=reports.filter(report=>matches(report.title,report.summary,report.report_id,report.horizon_id));
  const historical=versions.filter(row=>matches(row.title,row.report_id));
  return <section className="library-panel" aria-label="资料库">
    <ModuleHeading title="资料库" icon="materials">
      <Button onClick={()=>window.horizon.send({action:'choose_archive_source'})}>添加资料</Button>
    </ModuleHeading>
    {intakeError&&<p role="alert" className="notice">{intakeError}</p>}
    {selection&&<form key={selection.selectionId} aria-label="添加资料" className="library-intake" onSubmit={event=>{
      event.preventDefault();
      const data=new FormData(event.currentTarget);
      window.horizon.send({action:'review_selected_document',selectionId:selection.selectionId,
        judgment:data.get('judgment'),title:data.get('title'),summary:data.get('summary'),citation:data.get('citation')||null});
      setSelection(null);
    }}>
      <label>标题<TextInput name="title" defaultValue={selection.fileName} required maxLength={500}/></label>
      <label>摘要<MultilineInput name="summary" defaultValue={selection.fileName} required maxLength={2000}/></label>
      <p>类型：本地文件</p><p>文件地址：{selection.filePath}</p>
      <label>状态<select name="judgment" defaultValue="trusted"><option value="trusted">可信</option>
        <option value="questionable">存疑</option><option value="retired">弃用</option></select></label>
      <label>学术引用（选填）<TextInput name="citation" maxLength={2000}/></label>
      <div><Button type="submit">提交审核</Button><Button type="button" onClick={()=>setSelection(null)}>取消</Button></div>
    </form>}
    <div className="library-search" role="search" aria-label="资料库搜索导航栏">
      <TextInput type="search" aria-label="搜索资料库" placeholder="搜索资料库" value={query} onChange={event=>setQuery(event.target.value)}/>
    </div>
    {documents.length+articles.length+historical.length===0?<p className="library-empty" role="status">没有匹配的资料。</p>:
      <ResultCards label="资料库结果">
        {documents.map(source=><ResultCard key={'document:'+source.source_id}
          title={<>{source.title} <TestTag tags={source.tags}/></>} summary={source.summary??''}
          status={source.file_missing?"文件丢失 · NA":({trusted:"可信",questionable:"存疑",retired:"弃用"}[source.judgment??"trusted"])} selected={selectedDocument===source.source_id} onOpen={()=>openDocument(source)}/>)}
        {articles.map(report=><ResultCard key={'report:'+report.report_id}
          title={report.title} summary={report.summary} status={assessmentDecisions[report.assessment?.decision??report.status]}
          selected={selectedReport===report.report_id} onOpen={()=>openReport(report.report_id)}/>)}
        {historical.map(row=><ResultCard key={row.report_id+':'+row.version} title={row.title}
          summary="" status={'v'+row.version}
          selected={selectedVersion?.report_id===row.report_id && selectedVersion.version===row.version}
          onOpen={()=>openVersion(row)}/>)}
      </ResultCards>}
  </section>;
}
