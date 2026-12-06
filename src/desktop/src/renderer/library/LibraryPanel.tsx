import {SourceAddressField} from './SourceAddressField';
import {FixedSelect} from '../common/elements/ChoiceElements';
import {useEffect,useState} from 'react';
import {type ArchiveSource} from './ArchiveSourcesPanel';
import {reportJudgments,type ArchiveReport} from './ArchiveReportsPanel';
import {ModuleHeading} from '../common/ModuleHeading';
import type {ReportVersion} from './EditorReports';
import {ResultCard,ResultCards} from '../common/ResultCards';
import {TestTag} from './TestCleanupPanel';
import {Button} from '../common/elements/Button';
import {MultilineInput,TextInput} from '../common/elements/FormElements';

export function MaterialResult({source,...props}:{source:ArchiveSource}&Pick<React.ComponentProps<typeof ResultCard>,'selected'|'onOpen'|'action'>){
  return <ResultCard {...props}
          title={<>{source.title} <TestTag tags={source.tags}/></>} summary={source.summary??''}
          status={source.file_missing?"文件丢失 · NA":({trusted:"可信",questionable:"存疑",retired:"弃用"}[source.judgment??"trusted"])}/>;
}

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
  const [intake,setIntake]=useState<'choose'|'web'|'text'|null>(null);
  const [content,setContent]=useState('');
  const [contentTitle,setContentTitle]=useState('');
  const [contentSummary,setContentSummary]=useState('');
  const [intakeError,setIntakeError]=useState('');
  useEffect(()=>window.horizon.subscribe(event=>{
    if(event.kind==='document_intake_error')setIntakeError(event.data);
    if(event.kind==='content_material_requested'){setIntake(null);setContent('');setContentTitle('');setContentSummary('');setIntakeError('');}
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
    matches(source.title,source.summary,source.source_address,source.source_id,source.horizon_id));
  const articles=reports.filter(report=>matches(report.title,report.summary,report.report_id,report.horizon_id));
  const historical=versions.filter(row=>matches(row.title,row.report_id));
  return <section className="library-panel" aria-label="资料库">
    <ModuleHeading title="资料库" icon="materials">
      <Button onClick={()=>{setSelection(null);setIntake('choose');setIntakeError('');}}>添加资料</Button>
    </ModuleHeading>
    {intakeError&&<p role="alert" className="notice">{intakeError}</p>}
    {intake==='choose'&&<div aria-label="资料来源">
      <Button onClick={()=>{setIntake(null);window.horizon.send({action:'choose_archive_source'});}}>本地文件</Button>
      {(['web','text'] as const).map(kind=><Button key={kind} onClick={()=>{setIntake(kind);setContent('');setContentTitle('');setContentSummary('');}}>{kind==='web'?'网页':'纯文本'}</Button>)}
      <Button onClick={()=>setIntake(null)}>取消</Button>
    </div>}
    {(intake==='web'||intake==='text')&&<form className="library-intake" aria-label="添加资料" onSubmit={event=>{
      event.preventDefault();
      const fields=new FormData(event.currentTarget);
      window.horizon.send({action:'source_register_content',operation_id:crypto.randomUUID(),source_kind:intake,
        content,source_address:fields.get('source_address')||null,title:contentTitle,summary:contentSummary,judgment:fields.get('judgment')});
    }}>
      <label>{intake==='web'?'网页地址':'纯文本内容'}
        {intake==='web'?<TextInput type="url" required value={content} onChange={event=>setContent(event.target.value)}
          onBlur={()=>{if(!contentTitle)setContentTitle(content.slice(0,500));if(!contentSummary)setContentSummary(content.slice(0,2000));}}/>:
          <MultilineInput required value={content} onChange={event=>setContent(event.target.value)}
            onBlur={()=>{if(!contentTitle)setContentTitle(content.trim().split(/\r?\n/)[0].slice(0,500));if(!contentSummary)setContentSummary(content.trim().slice(0,2000));}}/>}
      </label>
      <label>标题<TextInput required maxLength={500} value={contentTitle} onChange={event=>setContentTitle(event.target.value)}/></label>
      <label>摘要<MultilineInput required maxLength={2000} value={contentSummary} onChange={event=>setContentSummary(event.target.value)}/></label>
      <label>状态<FixedSelect name="judgment" defaultValue="trusted"><option value="trusted">可信</option>
        <option value="questionable">存疑</option><option value="retired">弃用</option></FixedSelect></label>
      <SourceAddressField/>
      <Button type="submit">提交审核</Button><Button type="button" onClick={()=>setIntake(null)}>取消</Button>
    </form>}
    {selection&&<form key={selection.selectionId} aria-label="添加资料" className="library-intake" onSubmit={event=>{
      event.preventDefault();
      const data=new FormData(event.currentTarget);
      window.horizon.send({action:'review_selected_document',selectionId:selection.selectionId,
        judgment:data.get('judgment'),title:data.get('title'),summary:data.get('summary'),source_address:data.get('source_address')||null});
      setSelection(null);
    }}>
      <label>标题<TextInput name="title" defaultValue={selection.fileName} required maxLength={500}/></label>
      <label>摘要<MultilineInput name="summary" defaultValue={selection.fileName} required maxLength={2000}/></label>
      <p>类型：本地文件</p><p>文件地址：{selection.filePath}</p>
      <label>状态<FixedSelect name="judgment" defaultValue="trusted"><option value="trusted">可信</option>
        <option value="questionable">存疑</option><option value="retired">弃用</option></FixedSelect></label>
      <SourceAddressField initial={selection.filePath}/>
      <div><Button type="submit">提交审核</Button><Button type="button" onClick={()=>setSelection(null)}>取消</Button></div>
    </form>}
    <div className="library-search" role="search" aria-label="资料库搜索导航栏">
      <TextInput type="search" aria-label="搜索资料库" placeholder="搜索资料库" value={query} onChange={event=>setQuery(event.target.value)}/>
    </div>
    {documents.length+articles.length+historical.length===0?<p className="library-empty" role="status">没有匹配的资料。</p>:
      <ResultCards label="资料库结果">
        {documents.map(source=><MaterialResult key={'document:'+source.source_id} source={source} selected={selectedDocument===source.source_id} onOpen={()=>openDocument(source)}/>)}
        {articles.map(report=><ResultCard key={'report:'+report.report_id}
          title={report.title} summary={report.summary} status={report.file_path===null?"文件丢失 · NA":reportJudgments[report.assessment?.decision??report.status]}
          selected={selectedReport===report.report_id} onOpen={()=>openReport(report.report_id)}/>)}
        {historical.map(row=><ResultCard key={row.report_id+':'+row.version} title={row.title}
          summary="" status={'v'+row.version}
          selected={selectedVersion?.report_id===row.report_id && selectedVersion.version===row.version}
          onOpen={()=>openVersion(row)}/>)}
      </ResultCards>}
  </section>;
}
