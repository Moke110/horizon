import {CopyEntryId} from './HpediaIdentity';
import {ResultCard,ResultCards} from '../common/ResultCards';
import {termLinkLabels} from './HpediaPanel';
import type {CardSummary} from './KnowledgeCardPanel';
import {MainPanelDialog,MultilineInput,TextInput} from '../common/elements/FormElements';
import {Button} from '../common/elements/Button';
import {SegmentedChoice} from '../common/elements/SegmentedChoice';
import {Checkbox} from '../common/elements/ChoiceElements';
import {TestTag} from '../library/TestCleanupPanel';
import {KnowledgeHistoryPanel} from './KnowledgeHistoryPanel';
import {useWritingRules,WritingCount} from './writingRules';
import React,{useEffect,useRef,useState} from 'react';
import type {Frontier,FrontierSummary} from './KnowledgePanel';
import type {ArchiveSource} from '../library/ArchiveSourcesPanel';
import type {ArchiveReport} from '../library/ArchiveReportsPanel';

type Progress={tags?:string[];progress_id:string;frontier_id:string;version:number;content:string;source_ids:string[];disconnected_source_ids?:string[]};
type Selection={kind:'create';nonce:string}|{kind:'open';nonce:string;id:string;version:number};
type Tracking={frontier_id:string;progress:Progress[]};

const statusText:Record<string,string>={following:'关注中',paused:'已暂停',resolved:'已解决',deleted:'已删除'};

export function FrontierResult({item,terms,deleted,ownerName,selected,onOpen}:{
  item:FrontierSummary;
  terms:CardSummary[];
  deleted?:Record<string,string>;
  ownerName?:string;
  selected:boolean;
  onOpen:()=>void;
}){
  return <ResultCard
    title={<>{termLinkLabels(item.question,terms,deleted)} <TestTag tags={item.tags}/></>}
    summary={termLinkLabels(item.description||'',terms,deleted)}
    entry={{tracked:item.tracked??(item.status==='following'),status:statusText[item.status]}}
    status={ownerName}
    selected={selected} onOpen={onOpen}/>;
}

const frontierOptions = [['following','关注中'],['paused','已暂停'],['resolved','已解决']] as const;
type Mode = 'view' | 'create' | 'edit' | 'progress';
type Pending = {id:string; entity:'frontier'|'progress'; confirmed?:boolean};

export function FrontierTracking({frontiers,terms,deleted={},matches,createRequest,sources,reports,opened,openDetail,closeDetail,
  send,openSource,openReport,lookup,boardFrontier,ownerName,detailOwner,renderReview}:{
  lookup?:{id:string;version:number;nonce:string;edit?:boolean};
  boardFrontier?:FrontierSummary;
  ownerName?:string;
  detailOwner?:string;
  frontiers:FrontierSummary[];
  terms:CardSummary[];
  deleted?:Record<string,string>;
  matches:(text:string,status:string,ids:string[],tracked:boolean)=>boolean;
  createRequest:number;
  sources:ArchiveSource[];
  reports:ArchiveReport[];
  opened:boolean;
  openDetail:()=>void;
  closeDetail:()=>void;
  renderReview:(operationId:string)=>React.ReactNode;
  send:(command:Record<string,unknown>)=>void;
  openSource:(source:ArchiveSource)=>void;
  openReport:(reportId:string)=>void;
}){
  const [selection,setSelection]=useState<Selection|null>(()=>boardFrontier?{kind:'open',id:boardFrontier.frontier_id,version:boardFrontier.version,nonce:crypto.randomUUID()}:null);
  const [view,setView]=useState<Frontier|null>(null);
  const [historyOpen,setHistoryOpen]=useState(false);
  const [tracking,setTracking]=useState<Tracking|null>(null);
  const [mode,setMode]=useState<Mode>('view');
  const [draft,setDraft]=useState<Progress|null>(null);
  const [summary,setSummary]=useState('');
  const [progressContent,setProgressContent]=useState('');
  const [sourceIds,setSourceIds]=useState<string[]>([]);
  const editingSummary=mode==='create'||mode==='edit';
  const writing=useWritingRules('frontier','description',summary,opened&&(editingSummary||mode==='progress'));
  const unchangedSummary=mode==='edit'&&summary===view?.description;
  const invalidSummary=editingSummary&&!unchangedSummary&&(writing.overLimit||!summary.trim());
  const byteLimit=writing.byteLimits.progress_content;
  const sourceLimit=writing.itemLimits.source_ids;
  const progressBytes=mode==='progress'?new TextEncoder().encode(progressContent).length:0;
  const progressOverLimit=byteLimit!==undefined&&progressBytes>byteLimit;
  const sourcesOverLimit=sourceLimit!==undefined&&sourceIds.length>sourceLimit;
  const [status,setStatus]=useState('following');
  const [message,setMessage]=useState('');
  const [reviewId,setReviewId]=useState('');
  const selectedId=selection?.kind==='open'?selection.id:null;
  const read=useRef<{id:string;operationId:string;edit?:boolean}|null>(null);
  const pending=useRef<Pending|null>(null);
  const sending=useRef(send);
  sending.current=send;

  function clearPending() {
    pending.current=null;
    setReviewId('');
  }

  useEffect(()=>window.horizon.subscribe(event=>{
    const work=pending.current;
    const request=read.current;
    if(event.kind==='frontier_view'){
      const result=event.data;
      if(result?.frontier_id===request?.id && result?.read_operation_id===request?.operationId){
        setView(result);
        setMessage('');
        if(request?.edit&&result.status!=='deleted'){
          request.edit=false;
          setStatus(result.status);
          setSummary(result.description??'');
          setMode('edit');
        }
      }
      if(work?.entity==='frontier' && result?.operation_id===work.id){
        clearPending();
        setView(result);
        setMode('view');
        setMessage('');
        setSelection({kind:'open',id:result.frontier_id,version:result.version,nonce:crypto.randomUUID()});
      }
    }
    if(event.kind==='frontier_tracking' && event.data.frontier_id===request?.id){
      setTracking(event.data);
      if(work?.entity==='progress' && work.confirmed){
        clearPending();
        setMode('view');
        setMessage('');
      }
    }
    if(event.kind==='frontier_tracking_invalidated' && request && event.data.includes(request.id)){
      sending.current({action:'frontier_tracking',frontier_id:request.id});
    }
    if(event.kind==='frontier_confirmation' && work && event.data.operation_id===work.id){
      if(event.data.status==='confirmed')work.confirmed=true;
      if(event.data.status==='rejected'||event.data.status==='expired'){
        clearPending();
        setMessage(event.data.status==='expired'?'确认已过期。':'已取消修改。');
      }
    }
    if(event.kind==='command_error'){
      if(work && event.data.operation_id===work.id)clearPending();
      else if(!request || event.data.operation_id!==request.operationId)return;
      setMessage(event.data.message||event.data.code||'请检查后重试。');
    }
  }),[]);

  useEffect(()=>{
    if(!opened || !selectedId)return;
    const operationId=crypto.randomUUID();
    read.current={id:selectedId,operationId,edit:lookup?.nonce===selection?.nonce&&lookup?.edit};
    sending.current({action:'frontier_open',operation_id:operationId,frontier_id:selectedId});
    sending.current({action:'frontier_tracking',frontier_id:selectedId});
    return ()=>{read.current=null;};
  },[opened,selection?.nonce]);

  function show(next:Selection) {
    setHistoryOpen(false);
    clearPending();
    setSelection(next);
    setView(null);
    setTracking(null);
    setMessage('');
    setDraft(null);
    setSummary('');
    setStatus('following');
    setMode(next.kind==='create'?'create':'view');
    openDetail();
  }

  useEffect(()=>{if(lookup)show({kind:'open',...lookup});},[lookup]);
  const lastCreate=useRef(createRequest);
  useEffect(()=>{
    if(lastCreate.current!==createRequest){
      lastCreate.current=createRequest;
      show({kind:'create',nonce:crypto.randomUUID()});
    }
  },[createRequest]);

  function submit(entity:Pending['entity'],action:string,fields:object) {
    if(pending.current)return;
    const id=crypto.randomUUID();
    pending.current={id,entity};
    setReviewId(id);
    setMessage('');
    send({action,schema_version:1,operation_id:id,...fields});
  }

  function changeMode(next:Mode) {
    setHistoryOpen(false);
    clearPending();
    setMessage('');
    setMode(next);
  }

  function startProgress(progress:Progress|null) {
    setDraft(progress);
    setProgressContent(progress?.content??'');
    setSourceIds(progress?.source_ids??[]);
    changeMode('progress');
  }

  function cancel() {
    if(mode==='view'||mode==='create'||pending.current){
      setHistoryOpen(false);
      clearPending();
      closeDetail();
    }else{
      changeMode('view');
    }
  }

  function save(event:React.FormEvent<HTMLFormElement>) {
    if(invalidSummary||(mode==='progress'&&(progressOverLimit||sourcesOverLimit)))return;
    const fields=new FormData(event.currentTarget);
    if(mode==='progress' && selectedId){
      submit('progress',draft?'progress_update':'progress_create',{
        frontier_id:selectedId,
        ...(draft?{progress_id:draft.progress_id,expected_version:draft.version}:{}),
        content:progressContent,source_ids:sourceIds,
      });
    }else if(mode==='create'){
      submit('frontier','frontier_create',{question:fields.get('question'),description:fields.get('description'),status,relations:[]});
    }else if(view && mode==='edit'){
      const reason=String(fields.get('reason')||'').trim();
      submit('frontier','frontier_update',{
        frontier_id:view.frontier_id,expected_version:view.version,question:fields.get('question'),description:fields.get('description'),
        status,...(reason?{reason}:{}),
      });
    }
  }

  const progress=tracking?.frontier_id===selectedId?tracking.progress:[];
  const visibleFrontiers=frontiers.filter(item=>{
    const text=termLinkLabels(item.question+' '+item.description,terms,deleted);
    return item.status!=='deleted' && matches(text,item.status,item.term_ids||[],item.tracked??(item.status==='following'));
  });
  const title=mode==='view'?'前沿详情':mode==='create'?'新建前沿':mode==='edit'?'编辑前沿':draft?'编辑进展':'新增进展';
  const linkedIds=draft?.source_ids??[];
  const disconnected=draft?.disconnected_source_ids??[];
  const sourceName=(id:string)=>sources.find(source=>source.source_id===id)?.title
    ??reports.find(report=>report.report_id===id)?.title??id;
  function sourceChoice(id:string) {
    const checked=sourceIds.includes(id);
    return {
      name:'source_ids',value:id,checked,
      disabled:!checked&&sourceLimit!==undefined&&sourceIds.length>=sourceLimit,
      onChange:(event:React.ChangeEvent<HTMLInputElement>)=>{
        const selected=event.currentTarget.checked;
        setSourceIds(asOf=>selected?[...asOf,id]:asOf.filter(item=>item!==id));
      },
    };
  }
  function moveSource(index:number, offset:number) {
    setSourceIds(previous=>{
      const next=[...previous];
      const [item]=next.splice(index,1);
      next.splice(index+offset,0,item);
      return next;
    });
  }

  return <section hidden={!!boardFrontier} className="frontier-tracking" aria-label="前沿">
    <h2>前沿</h2>
    <ResultCards wide label="前沿结果">{visibleFrontiers.map(item=><FrontierResult key={item.frontier_id} item={item} terms={terms} deleted={deleted}
      ownerName={ownerName} selected={opened && selectedId===item.frontier_id}
      onOpen={()=>show({kind:'open',nonce:crypto.randomUUID(),id:item.frontier_id,version:item.version})}/>)}</ResultCards>
    {opened&&selection&&<MainPanelDialog key={mode} title={title} onCancel={cancel} closeLabel={mode==='view'?'关闭详情':'关闭'}
      onSave={mode==='view'?undefined:save} saveDisabled={!!reviewId||invalidSummary||(mode==='progress'&&(progressOverLimit||sourcesOverLimit))}>
      <div className="frontier-detail">
        {message&&<p role="alert">{message}</p>}
        {mode==='view' && (view?<section aria-label="前沿详情">
          <h3>{termLinkLabels(view.question,terms,deleted)} <TestTag tags={view.tags}/></h3>
          <p>{statusText[view.status]||view.status} · 版本 {view.version}</p>
          {detailOwner&&<p>{detailOwner}</p>}
          <CopyEntryId id={view.frontier_id}/>
          <p className="frontier-description">{termLinkLabels(view.description,terms,deleted)}</p>
          {view.was_resolved&&<p>解决记录 · {view.resolved_at!=null?new Date(view.resolved_at*1000).toLocaleString():'已标记解决'}</p>}
          {view.status!=='deleted'&&<>
            <Button type="button" disabled={!!reviewId} onClick={()=>{setStatus(view.status);setSummary(view.description??'');changeMode('edit');}}>编辑前沿</Button>
          </>}
          <Button type="button" aria-expanded={historyOpen} aria-controls="knowledge-history"
            onClick={()=>setHistoryOpen(open=>!open)}>{historyOpen?'收起版本历史':'版本历史'}</Button>
          {historyOpen&&<KnowledgeHistoryPanel kind="frontier" id={view.frontier_id} currentVersion={view.version}
            onCommand={command=>send(command as Record<string,unknown>)} onClose={()=>setHistoryOpen(false)}
            onUndoApplied={()=>show({kind:'open',id:view.frontier_id,version:view.version,nonce:crypto.randomUUID()})}/>}
          <section aria-label="前沿进展">
            <h3>进展</h3>
            {view.status!=='deleted'&&<Button type="button" disabled={!!reviewId} onClick={()=>startProgress(null)}>新增进展</Button>}
            {!tracking?<p role="status">正在读取进展…</p>:progress.length===0?<p>尚无进展。</p>:progress.map(item=><article key={item.progress_id}>
              <p>{item.content} <TestTag tags={item.tags}/></p>
              {item.source_ids.length>0&&<ul aria-label="进展来源">{item.source_ids.map(id=>{
                if(item.disconnected_source_ids?.includes(id))return <li key={id}>来源库未连接 · {id}</li>;
                if(id.startsWith('r-')){
                  const report=reports.find(row=>row.report_id===id);
                  return <li key={id}>{report?<Button type="button" onClick={()=>openReport(id)}>报道 · {report.title}</Button>:'报道已删除'}</li>;
                }
                const source=sources.find(row=>row.source_id===id);
                return <li key={id}>{source?<Button type="button" onClick={()=>openSource(source)}>
                  {id.startsWith('d-')?'文档 · ':''}{source.title}</Button>:'来源已移除'}</li>;
              })}</ul>}
              {view.status!=='deleted'&&<>
                <Button type="button" disabled={!!reviewId} onClick={()=>startProgress(item)}>编辑进展</Button>
                <Button type="button" disabled={!!reviewId} onClick={()=>submit('progress','progress_delete',{
                  frontier_id:view.frontier_id,progress_id:item.progress_id,expected_version:item.version,
                })}>删除进展</Button>
              </>}
            </article>)}
          </section>
        </section>:!message&&<p role="status">正在读取完整已提交版本…</p>)}
        {(mode==='create'||mode==='edit')&&<fieldset className="frontier-fields" disabled={!!reviewId}>
          <label>关注问题<TextInput name="question" required maxLength={1000} defaultValue={view?.question??''}/></label>
          {writing.fields.question&&<small>{writing.fields.question}</small>}
          <label>摘要<MultilineInput name="description" maxLength={16000} value={summary}
            required={!unchangedSummary} aria-invalid={writing.overLimit&&!unchangedSummary||undefined}
            aria-describedby={writing.id} onChange={event=>setSummary(event.target.value)}/></label>
          <WritingCount fieldLabel="摘要" status={writing} unchanged={unchangedSummary}/>
          <SegmentedChoice label="状态" value={status} options={frontierOptions} onChange={setStatus}/>
          <Button type="button" className="serious-switch frontier-switch" role="switch" aria-label="追踪中"
            aria-checked={status==='following'} onClick={()=>setStatus(status==='following'?'paused':'following')}>
            <span aria-hidden="true" className="serious-pill"><span/></span><span>追踪中</span>
          </Button>
          {mode==='edit'&&<label>保存理由（可选）<TextInput name="reason" maxLength={500}/></label>}
          {mode==='edit'&&view&&<Button variant="warning" type="button" disabled={!!reviewId}
            onClick={()=>submit('frontier','frontier_delete',{frontier_id:view.frontier_id,expected_version:view.version})}>删除前沿</Button>}
        </fieldset>}
        {mode==='progress'&&<fieldset className="frontier-fields" disabled={!!reviewId}>
          <label>进展内容<MultilineInput name="content" required value={progressContent}
            aria-invalid={progressOverLimit||undefined} aria-describedby={writing.id}
            onChange={event=>setProgressContent(event.target.value)}/></label>
          <p id={writing.id} role={progressOverLimit?'alert':'status'}>
            {writing.fields.progress_content} {byteLimit!==undefined&&`${progressBytes} / ${byteLimit} UTF-8 字节`}
          </p>
          {writing.fields.source_ids&&<small>{writing.fields.source_ids} {sourceLimit!==undefined&&`${sourceIds.length} / ${sourceLimit}`}</small>}
          <fieldset><legend>文档和来源</legend>{sources.filter(source=>!disconnected.includes(source.source_id)).map(source=><Checkbox
            key={source.source_id} {...sourceChoice(source.source_id)}>
            {source.title}
          </Checkbox>)}</fieldset>
          <fieldset><legend>报道</legend>{reports.filter(report=>!disconnected.includes(report.report_id)).map(report=><Checkbox
            key={report.report_id} {...sourceChoice(report.report_id)}>
            {report.title}
          </Checkbox>)}</fieldset>
          {linkedIds.filter(id=>disconnected.includes(id)||!sources.some(source=>source.source_id===id)&&!reports.some(report=>report.report_id===id))
            .map(id=><Checkbox key={id} {...sourceChoice(id)}>
              {disconnected.includes(id)?'来源库未连接':id.startsWith('r-')?'报道已删除':'来源已移除'} · {id}
            </Checkbox>)}
          {sourceIds.length>1&&<ol aria-label="来源顺序">{sourceIds.map((id,index)=><li key={id}>
            {sourceName(id)}{' '}
            <Button type="button" aria-label={`${sourceName(id)}上移`} disabled={index===0} onClick={()=>moveSource(index,-1)}>上移</Button>
            <Button type="button" aria-label={`${sourceName(id)}下移`} disabled={index===sourceIds.length-1} onClick={()=>moveSource(index,1)}>下移</Button>
          </li>)}</ol>}
        </fieldset>}
        {reviewId&&(renderReview(reviewId)||<p role="status">正在提交审核…</p>)}
      </div>
    </MainPanelDialog>}
  </section>;
}
