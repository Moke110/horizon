import {ResultCard,ResultCards} from '../common/ResultCards';
import {termLinkLabels} from './HpediaPanel';
import type {CardSummary} from './KnowledgeCardPanel';
import {MainPanelDialog,MultilineInput,TextInput} from '../common/elements/FormElements';
import {Button} from '../common/elements/Button';
import {SegmentedChoice} from '../common/elements/SegmentedChoice';
import {PillSwitch} from '../common/elements/ChoiceElements';
import {TestTag} from '../library/TestCleanupPanel';
import {useWritingRules,WritingCount} from './writingRules';
import React,{useEffect,useRef,useState} from 'react';
import type {Frontier,FrontierSummary} from './KnowledgePanel';
import type {ArchiveSource} from '../library/ArchiveSourcesPanel';
import type {ArchiveReport} from '../library/ArchiveReportsPanel';

type Progress={title?:string;tags?:string[];progress_id:string;frontier_id:string;version:number;content:string;source_ids:string[];disconnected_source_ids?:string[]};
type Selection={kind:'create';nonce:string}|{kind:'open';nonce:string;id:string;version:number};
type Tracking={frontier_id:string;progress:Progress[]};

const statusText:Record<string,string>={following:'关注中',paused:'已暂停',resolved:'已解决',deleted:'已删除'};

export function FrontierResult({item,terms,deleted,ownerName,selected,onOpen,action}:{
  item:FrontierSummary;
  terms:CardSummary[];
  deleted?:Record<string,string>;
  ownerName?:string;
  action?:React.ReactNode;
  selected:boolean;
  onOpen:()=>void;
}){
  return <ResultCard
    title={<>{termLinkLabels(item.question,terms,deleted)} <TestTag tags={item.tags}/></>}
    summary={termLinkLabels(item.description||'',terms,deleted)}
    entry={{tracked:item.tracked??(item.status==='following'),status:statusText[item.status]}}
    status={ownerName}
    selected={selected} onOpen={onOpen} action={action}/>;
}

const frontierOptions = [['following','关注中'],['paused','已暂停'],['resolved','已解决']] as const;
type Mode = 'view' | 'create';
type Pending = {id:string};

export function FrontierTracking({frontiers,terms,deleted={},matches,createRequest,sources,reports,opened,openDetail,closeDetail,
  send,openSource,openReport,lookup,boardFrontier,ownerName,detailOwner,workspaces,onAddProgress,renderReview}:{
  lookup?:{id:string;version:number;nonce:string;edit?:boolean};
  boardFrontier?:FrontierSummary;
  ownerName?:string;
  detailOwner?:string;
  workspaces:{path:string;name:string}[];
  onAddProgress:(workspace:string,id:string)=>void;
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
  const [choosing,setChoosing]=useState(false);
  const [tracking,setTracking]=useState<Tracking|null>(null);
  const [mode,setMode]=useState<Mode>('view');
  const [summary,setSummary]=useState('');
  const writing=useWritingRules('frontier','description',summary,opened&&mode==='create');
  const invalidSummary=mode==='create'&&(writing.overLimit||!summary.trim());
  const [status,setStatus]=useState('following');
  const [message,setMessage]=useState('');
  const [reviewId,setReviewId]=useState('');
  const selectedId=selection?.kind==='open'?selection.id:null;
  const read=useRef<{id:string;operationId:string}|null>(null);
  const pending=useRef<Pending|null>(null);
  const sending=useRef(send);
  sending.current=send;
  const dismiss=useRef(closeDetail);
  dismiss.current=closeDetail;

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
      }
      if(work && result?.operation_id===work.id){
        clearPending();
        if(result.status==='deleted'){dismiss.current();return;}
        setView(result);
        setMode('view');
        setMessage('');
        setSelection({kind:'open',id:result.frontier_id,version:result.version,nonce:crypto.randomUUID()});
      }
    }
    if(event.kind==='frontier_tracking' && event.data.frontier_id===request?.id){
      setTracking(event.data);
    }
    if(event.kind==='frontier_tracking_invalidated' && request && event.data.includes(request.id)){
      sending.current({action:'frontier_tracking',frontier_id:request.id});
    }
    if(event.kind==='frontier_confirmation' && work && event.data.operation_id===work.id){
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
    read.current={id:selectedId,operationId};
    sending.current({action:'frontier_open',operation_id:operationId,frontier_id:selectedId});
    sending.current({action:'frontier_tracking',frontier_id:selectedId});
    return ()=>{read.current=null;};
  },[opened,selection?.nonce]);

  function show(next:Selection) {
    setChoosing(false);
    clearPending();
    setSelection(next);
    setView(null);
    setTracking(null);
    setMessage('');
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

  function submit(action:string,fields:object) {
    if(pending.current)return;
    const id=crypto.randomUUID();
    pending.current={id};
    setReviewId(id);
    setMessage('');
    send({action,schema_version:1,operation_id:id,...fields});
  }

  function cancel() {
    setChoosing(false);
    clearPending();
    closeDetail();
  }

  function save(event:React.FormEvent<HTMLFormElement>) {
    if(invalidSummary)return;
    const fields=new FormData(event.currentTarget);
    if(mode==='view'&&view){
      submit('frontier_update',{frontier_id:view.frontier_id,expected_version:view.version,description:fields.get('description')});
      return;
    }
    submit('frontier_create',{question:fields.get('question'),description:summary,status,relations:[]});
  }

  const progress=tracking?.frontier_id===selectedId?tracking.progress:[];
  const visibleFrontiers=frontiers.filter(item=>{
    const text=termLinkLabels(item.question+' '+item.description,terms,deleted);
    return item.status!=='deleted' && matches(text,item.status,item.term_ids||[],item.tracked??(item.status==='following'));
  });
  const title=mode==='view'?'前沿详情':'新建前沿';
  return <section hidden={!!boardFrontier} className="frontier-tracking" aria-label="前沿">
    <h2>前沿</h2>
    <ResultCards wide label="前沿结果">{visibleFrontiers.map(item=><FrontierResult key={item.frontier_id} item={item} terms={terms} deleted={deleted}
      ownerName={ownerName} selected={opened && selectedId===item.frontier_id}
      onOpen={()=>show({kind:'open',nonce:crypto.randomUUID(),id:item.frontier_id,version:item.version})}/>)}</ResultCards>
    {opened&&selection&&<MainPanelDialog key={mode} title={title} onCancel={cancel} closeLabel={mode==='view'?'关闭详情':'关闭'}
      beforeSave={mode==='view'&&view&&<Button variant="warning" type="button" disabled={!!reviewId} onClick={()=>
        submit('frontier_delete',{frontier_id:view.frontier_id,expected_version:view.version})}>删除前沿</Button>}
      onSave={mode==='create'||view?save:undefined} saveDisabled={!!reviewId||invalidSummary}>
      <div className="frontier-detail">
        {message&&<p role="alert">{message}</p>}
        {mode==='view' && (view?<section aria-label="前沿详情">
          <h3>{termLinkLabels(view.question,terms,deleted)} <TestTag tags={view.tags}/></h3>
          <label>描述<MultilineInput key={view.frontier_id+view.version} name="description" required
            defaultValue={view.description} disabled={!!reviewId}/></label>
          <PillSwitch type="button" aria-checked={view.tracked??view.status==='following'} disabled={!!reviewId} onClick={()=>
            submit('frontier_update',{frontier_id:view.frontier_id,expected_version:view.version,tracked:!(view.tracked??view.status==='following')})}>追踪中</PillSwitch>
          <section aria-label="前沿进展"><h3>进展</h3>
            {!tracking?<p role="status">正在读取进展…</p>:progress.length===0?<p>尚无进展。</p>:progress.map((item,index)=><article key={item.progress_id}>
              <h4>{item.title||`进展 ${index+1}`}</h4><p>{item.content}</p>
              {item.source_ids.map(id=>{
                const source=sources.find(row=>row.source_id===id),report=reports.find(row=>row.report_id===id);
                return <div className="frontier-source" key={id}><span>{item.disconnected_source_ids?.includes(id)?'来源库未连接':source?.title||report?.title||'来源已移除'}</span>
                  {!item.disconnected_source_ids?.includes(id)&&(source||report)&&<Button type="button" onClick={()=>source?openSource(source):openReport(id)}>查看资料</Button>}</div>;
              })}
            </article>)}
            <Button type="button" className="frontier-add-progress" aria-expanded={choosing} onClick={()=>setChoosing(value=>!value)}>由Horizon添加进展</Button>
            {choosing&&(workspaces.length?workspaces.map(workspace=><Button type="button" key={workspace.path}
              onClick={()=>onAddProgress(workspace.path,view.frontier_id)}>工作区 - {workspace.name}</Button>):
              <p role="alert">请在已有或新工作区激活知识库「{detailOwner}」。</p>)}
          </section>
        </section>:!message&&<p role="status">正在读取完整已提交版本…</p>)}
        {mode==='create'&&<fieldset className="frontier-fields" disabled={!!reviewId}>
          <label>关注问题<TextInput name="question" required maxLength={1000} defaultValue={view?.question??''}/></label>
          {writing.fields.question&&<small>{writing.fields.question}</small>}
          <label>摘要<MultilineInput name="description" maxLength={16000} value={summary}
            required aria-invalid={writing.overLimit||undefined}
            aria-describedby={writing.id} onChange={event=>setSummary(event.target.value)}/></label>
          <WritingCount fieldLabel="摘要" status={writing}/>
          <SegmentedChoice label="状态" value={status} options={frontierOptions} onChange={setStatus}/>
          <PillSwitch className="gui-button gui-button-standard frontier-switch" aria-label="追踪中"
            aria-checked={status==='following'} onClick={()=>setStatus(status==='following'?'paused':'following')}>
            追踪中
          </PillSwitch>
        </fieldset>}
        {reviewId&&(renderReview(reviewId)||<p role="status">正在提交审核…</p>)}
      </div>
    </MainPanelDialog>}
  </section>;
}
