import {knowledgeLabel,knowledgeText} from './knowledgeLabel';
import {SegmentedChoice} from '../common/elements/SegmentedChoice';
import './encyclopedia.css';
import {FrontierResult} from './FrontierTracking';
import {CopyEntryId,matchesEntryId} from './HpediaIdentity';
import {ResultCard,ResultCards} from '../common/ResultCards';
import {useModuleSearch} from '../common/ModuleSearch';
import {ModuleHeading} from '../common/ModuleHeading';
import {Button} from '../common/elements/Button';
import {MultilineInput} from '../common/elements/FormElements';
import {FixedSelect} from '../common/elements/ChoiceElements';
import {TestTag} from '../library/TestCleanupPanel';
import React, {useEffect, useId, useRef, useState} from 'react';
import {createPortal} from 'react-dom';
import {PediaCatalog,type PediaRecord} from './PediaCatalog';
import type {FrontierSummary} from './KnowledgePanel';
import {KnowledgeCardPanel,type CardSummary,type KnowledgeCard} from './KnowledgeCardPanel';

import {ConvergenceSelect,entryState,entryStateLabel,type Certainty,type Convergence,type EntryState} from './ConvergenceSelect';

export type Question = {
  tags?:string[];
  question_id:string;
  version:number;
  prompt:string;
  answer:string;
  term_ids:string[];
  status?:'deleted';
  certainty?:Certainty;validity?:"valid"|"questionable";tracked?:boolean;convergence?:Convergence;
};

function referencedText(text:string, terms:CardSummary[], openTerm:(id:string)=>void, deleted:Record<string,string>) {
  return text.split(/(\[\[term:[^\[\]\s]+\]\])/).map((part,index)=>{
    if(!part.startsWith('[[term:'))return part;
    const id=part.slice(7,-2);
    const term=terms.find(candidate=>candidate.card_id===id);
    if(!term&&!deleted[id])return <span key={index}>{id}（待确认）</span>;
    return <Button key={index} type="button" className="hpedia-term-link"
      onClick={()=>openTerm(id)}>{term?.title??(id+'（条目已删除）')}</Button>;
  });
}

export function termLinkLabels(text:string,terms:CardSummary[],deleted:Record<string,string>={}){
  return text.replace(/\[\[term:([^\[\]\s]+)\]\]/g,
    (_,id:string)=>terms.find(term=>term.card_id===id)?.title??(id+(deleted[id]?'（条目已删除）':'（待确认）')));
}

function filterState(item: Parameters<typeof entryState>[0]) {
  const {certainty,tracked}=entryState(item);
  return {validity:certainty==='open'?'questionable' as const:'valid' as const,tracked};
}

export function QuestionContents({question,terms,openTerm,deleted}:{deleted:Record<string,string>;question:Question;terms:CardSummary[];openTerm:(id:string)=>void}) {
  return <>
    <h2 className="hpedia-text">{referencedText(question.prompt,terms,openTerm,deleted)} <TestTag tags={question.tags}/></h2>
    <CopyEntryId id={question.question_id}/>
    <p className="hpedia-text">{referencedText(question.answer,terms,openTerm,deleted)}</p>
    <p>{entryStateLabel(entryState(question))}</p>
  </>;
}

export function TermContents({term}:{term:KnowledgeCard}) {
  return <>
    <h2>{term.title} <TestTag tags={term.tags}/></h2>
    <CopyEntryId id={term.card_id}/>
    <p className="hpedia-text">{term.content}</p>
    <p>{entryStateLabel(entryState(term))}</p>
    {!!term.aliases.length&&<p>别名 {term.aliases.join('、')}</p>}
  </>;
}

export type PediaEntries = {terms:CardSummary[]; questions:Question[]; frontiers:FrontierSummary[]};

export type PediaEntryType = 'term'|'question'|'frontier';
type PediaCreation = {kind:PediaEntryType;owner:string};

export function HpediaPanel({questions,terms,deleted={},detailHost,openDetail,closeDetail,cardEditor,send,renderFrontiers,frontierRows=[],boardLink,scope:requestedScope='',setScope,requestCreation,creation,consumeCreation,pedias=[],pediaIdentity,otherPediaEntries={},openOwnedEntry}:{
  pedias?:PediaRecord[];
  pediaIdentity?:string;
  otherPediaEntries?:Record<string,PediaEntries>;
  openOwnedEntry?:(kind:string,id:string,owner:string)=>void;
  scope?:string;
  setScope?:(scope:string)=>void;
  requestCreation?:(request:PediaCreation)=>void;
  creation?:PediaCreation|null;
  consumeCreation?:()=>void;
  frontierRows?:{frontier_id:string;version:number}[];
  boardLink?:{kind:string;id:string};
  renderFrontiers:(matches:(text:string,state:string,ids:string[],tracked:boolean)=>boolean, createRequest:number, lookup?:{id:string;version:number;nonce:string}, showLocal?:boolean, localOwner?:string)=>React.ReactNode;
  closeDetail:()=>void;
  cardEditor:Pick<React.ComponentProps<typeof KnowledgeCardPanel>,'selected'|'viewEvent'|'commandError'>;
  deleted?:Record<string,string>;
  questions:Question[];
  terms:CardSummary[];
  detailHost:HTMLElement|null;
  openDetail:()=>void;
  send:(command:unknown)=>void;
}) {
  const [deletedLookup,setDeletedLookup]=useState('');
  const [frontierCreate,setFrontierCreate]=useState(0);
  const [frontierLookup,setFrontierLookup]=useState<{id:string;version:number;nonce:string}>();
  const [creationKind,setCreationKind]=useState<PediaEntryType|null>(null);
  const [creationOwner,setCreationOwner]=useState('');
  const [entryType,setEntryType]=useState('question');
  const [termRequest,setTermRequest]=useState<React.ComponentProps<typeof KnowledgeCardPanel>['openRequest']>(null);
  const [question,setQuestion]=useState<Question|null>(null);
  const [editing,setEditing]=useState(false);
  const [prompt,setPrompt]=useState('');
  const [answer,setAnswer]=useState('');
  const [convergence,setConvergence]=useState<EntryState>(()=>entryState());
  const [termChoice,setTermChoice]=useState('');
  const [selectedTerm,setSelectedTerm]=useState<KnowledgeCard|null>(null);
  const [waiting,setWaiting]=useState(false);
  const [error,setError]=useState('');
  const operation=useRef('');
  const expiryTimer=useRef(0);
  const termToRead=useRef('');
  const promptInput=useRef<HTMLTextAreaElement>(null);
  const answerInput=useRef<HTMLTextAreaElement>(null);
  const createMenuId=useId();
  const createMenu=useRef<HTMLDivElement>(null);
  const scope=pedias.some(pedia=>pedia.identity===requestedScope)?requestedScope:'';

  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
    if(event.kind==='question_view'){
      const value=event.data as Question;
      if(value.status==='deleted'){
        setQuestion(null);
        setEditing(false);
        return;
      }
      setQuestion(value);
      setEditing(false);
      setSelectedTerm(null);
    }
    if(event.kind==='card_view'&&event.data?.card_id===termToRead.current){
      termToRead.current='';
      setSelectedTerm(event.data as KnowledgeCard);
    }
    if(event.kind==='question_confirmation'&&event.data.operation_id===operation.current){
      window.clearTimeout(expiryTimer.current);
      if(event.data.status==='pending'){
        expiryTimer.current=window.setTimeout(()=>{
          operation.current='';
          setWaiting(false);
          setError('确认已过期。');
        },Math.max(0,event.data.expires_at*1000-Date.now()));
        return;
      }
      operation.current='';
      setWaiting(false);
      if(event.data.status==='returned'){
        setError(event.data.error?.message||'修改未提交，请重新审核。');
      }else if(event.data.status==='rejected'||event.data.status==='expired'){
        setError(event.data.status==='expired'?'确认已过期。':'已取消修改。');
      }
    }
    if(event.kind==='command_error'&&event.data.operation_id===operation.current){
      operation.current='';
      setWaiting(false);
      setError(event.data.message);
    }
    });
    return ()=>{unsubscribe();window.clearTimeout(expiryTimer.current);};
  },[]);

  const start=(selected:Question|null)=>{
    setTermRequest(null);
    setQuestion(selected);
    setPrompt(selected?.prompt??'');
    setAnswer(selected?.answer??'');
    setConvergence(entryState(selected??undefined));
    setSelectedTerm(null);
    setError('');
    setEditing(true);
    openDetail();
  };

  const show=(id:string)=>{
    setError('');
    setEditing(false);
    setSelectedTerm(null);
    setTermRequest(null);
    setQuestion(null);
    openDetail();
    send({action:'question_open',question_id:id});
  };

  const sendChange=(action:'question_create'|'question_update'|'question_delete')=>{
    if(waiting)return;
    operation.current=crypto.randomUUID();
    setWaiting(true);
    setError('');
    send({action,schema_version:1,operation_id:operation.current,
      ...(question?{question_id:question.question_id,expected_version:question.version}:{}),
      ...(action!=='question_delete'?{question:prompt,answer,...convergence}:{})});
  };

  const insertReference=(field:'prompt'|'answer')=>{
    const input=(field==='prompt'?promptInput:answerInput).current;
    if(!input||!termChoice)return;
    const value=field==='prompt'?prompt:answer;
    const marker='[[term:'+termChoice+']]';
    const {selectionStart,selectionEnd}=input;
    const next=value.slice(0,selectionStart)+marker+value.slice(selectionEnd);
    if(field==='prompt')setPrompt(next);else setAnswer(next);
    requestAnimationFrame(()=>{
      input.focus();
      input.setSelectionRange(selectionStart+marker.length,selectionStart+marker.length);
    });
  };

  const openTerm=(id:string)=>{
    if(deleted[id]){
      if(boardLink)openDetail();else closeDetail?.();
      setDeletedLookup(id);return;
    }
    setDeletedLookup('');
    termToRead.current=id;
    send({action:'card_open',card_id:id,operation_id:crypto.randomUUID()});
  };

  const showLocal=pedias.some(pedia=>pedia.identity===pediaIdentity)&&(!scope||scope===pediaIdentity);
  const pediaName=pedias.find(pedia=>pedia.identity===pediaIdentity)?.name;
  const localOwner=scope?undefined:pediaName;
  const otherPedias=pedias.filter(pedia=>(!scope||scope===pedia.identity)&&otherPediaEntries[pedia.identity]);
  const relatedTerms=[...(showLocal?terms:[]),...otherPedias.flatMap(pedia=>otherPediaEntries[pedia.identity].terms)];
  const filter=useModuleSearch(query=>{
    for(const pedia of otherPedias){
      const {terms, questions, frontiers}=otherPediaEntries[pedia.identity];
      const term=terms.find(item=>matchesEntryId(query,item.card_id,'t'));
      const question=questions.find(item=>matchesEntryId(query,item.question_id,'q'));
      const frontier=frontiers.find(item=>matchesEntryId(query,item.frontier_id,'f'));
      const entry=term?{kind:'term',id:term.card_id} as const:
        question?{kind:'question',id:question.question_id} as const:
        frontier?{kind:'frontier',id:frontier.frontier_id} as const:undefined;
      if(entry){
        setEntryType(entry.kind);
        openOwnedEntry?.(entry.kind,entry.id,pedia.identity);
        return true;
      }
    }
    if(!showLocal)return false;
    const removed=Object.keys(deleted).find(id=>matchesEntryId(query,id,id[0]));
    setDeletedLookup(removed??'');
    if(removed){closeDetail?.();return true;}
    const term=terms.find(item=>matchesEntryId(query,item.card_id,'t'));
    if(term){setEntryType('term');editTerm(term);return true;}
    const question=questions.find(item=>matchesEntryId(query,item.question_id,'q'));
    if(question){setEntryType('question');show(question.question_id);return true;}
    const frontier=frontierRows.find(item=>matchesEntryId(query,item.frontier_id,'f'));
    if(frontier){setEntryType('frontier');setFrontierLookup({id:frontier.frontier_id,version:frontier.version,nonce:crypto.randomUUID()});return true;}
    return false;
  });
  const [tracking,setTracking]=useState('all');
  const matchesTracking=(tracked:boolean)=>tracking==='all'||(tracking==='yes')===tracked;
  const matchesEntry=(text:string, item:Question|CardSummary, ids:string[])=>{
    const {validity,tracked}=filterState(item);
    return matchesTracking(tracked)&&filter.matches(text,validity,ids);
  };
  const matchesQuestion=(item:Question, ownerTerms:CardSummary[], ownerDeleted?:Record<string,string>)=>
    item.status!=='deleted'&&matchesEntry(termLinkLabels(item.prompt+' '+item.answer,ownerTerms,ownerDeleted),item,item.term_ids||[]);
  const matchesTerm=(term:CardSummary)=>term.status==='active'&&matchesEntry(
    [term.title,...(term.aliases||[]),term.content||''].join(' '),term,[term.card_id]);
  const visibleQuestions=questions.filter(item=>matchesQuestion(item,terms,deleted));
  const activeTerms=terms.filter(term=>term.status==='active');
  const editTerm=(term:CardSummary|null)=>{
    const nonce=crypto.randomUUID();
    setTermRequest(term?{kind:'open',id:term.card_id,version:term.version,nonce}:{kind:'create',nonce});
    if(boardLink)openDetail();else closeDetail();
  };
  const requestEntry=(kind:PediaEntryType)=>{
    if(scope){
      requestCreation?.({kind,owner:scope});
    }else{
      setCreationOwner('');
      setCreationKind(kind);
    }
  };
  useEffect(()=>{
    if(!creation||creation.owner!==pediaIdentity)return;
    consumeCreation?.();
    if(creation.kind==='term')editTerm(null);
    if(creation.kind==='question')start(null);
    if(creation.kind==='frontier'){
      setTermRequest(null);
      setSelectedTerm(null);
      setQuestion(null);
      setEditing(false);
      setFrontierCreate(value=>value+1);
    }
  },[creation,pediaIdentity]);
  const visibleTerms=terms.filter(matchesTerm);
  const termEditor=termRequest&&<KnowledgeCardPanel {...cardEditor} cards={terms} onCommand={send}
    embedded showList={false} termMode openRequest={termRequest} onDismiss={boardLink?undefined:()=>setTermRequest(null)}
    onCommitted={(id,version)=>setTermRequest({kind:'open',id,version,nonce:crypto.randomUUID()})}/>;
  const detail=boardLink&&termEditor?termEditor:selectedTerm?<article aria-label="术语">
    <button type="button" onClick={()=>setSelectedTerm(null)}>返回问题</button>
    <TermContents term={selectedTerm}/>
  </article>:editing?<form className="hpedia-form" onSubmit={event=>{
    event.preventDefault();
    sendChange(question?'question_update':'question_create');
  }}>
    <h2>{question?'编辑问答':'新增问答'}</h2>
    <label>题干<MultilineInput ref={promptInput} value={prompt} required onChange={event=>setPrompt(event.target.value)}/></label>
    <label>解答<MultilineInput ref={answerInput} value={answer} required onChange={event=>setAnswer(event.target.value)}/></label>
    <ConvergenceSelect value={convergence} onChange={setConvergence}/>
    <div className="hpedia-reference-picker">
      <label>引用术语<FixedSelect value={termChoice} onChange={event=>setTermChoice(event.target.value)}>
        <option value="">选择有效术语</option>
        {activeTerms.map(term=><option key={term.card_id} value={term.card_id}>{term.title}</option>)}
      </FixedSelect></label>
      <button type="button" disabled={!termChoice} onClick={()=>insertReference('prompt')}>引用到题干</button>
      <button type="button" disabled={!termChoice} onClick={()=>insertReference('answer')}>引用到解答</button>
    </div>
    <button type="submit" disabled={waiting}>提交审核</button>
    {question&&<button type="button" disabled={waiting} onClick={()=>setEditing(false)}>返回详情</button>}
  </form>:question?<article aria-label={knowledgeText('知识库问题','Knowledge question')}>
    <QuestionContents question={question} terms={terms} openTerm={openTerm} deleted={deleted}/>
    <button type="button" disabled={waiting} onClick={()=>start(question)}>编辑问答</button>
    <button type="button" disabled={waiting} onClick={()=>sendChange('question_delete')}>删除问答</button>
  </article>:null;

  useEffect(()=>{
    if(boardLink?.kind==='question'){
      send({action:'question_open',question_id:boardLink.id});
    }else if(boardLink?.kind==='term'){
      const term=terms.find(row=>row.card_id===boardLink.id);
      if(term)setTermRequest({kind:'open',id:term.card_id,version:term.version,nonce:crypto.randomUUID()});
    }
  },[boardLink]);

  if(boardLink)return detailHost?createPortal(<>{deleted[deletedLookup]?<p role="status">{deletedLookup} · 条目已删除</p>:detail}{error&&<p role="alert">{error}</p>}</>,detailHost):null;
  return <><section className="hpedia-panel" aria-label={knowledgeLabel()}>
    {termEditor}
    <ModuleHeading icon="hpedia" title={knowledgeLabel()}>
      <PediaCatalog pedias={pedias} scope={scope} send={send} onScope={next=>{
        setScope?.(next);
        setDeletedLookup('');
        closeDetail();
      }}/>
    </ModuleHeading>
    {creationKind&&<dialog className="modal" aria-label={knowledgeText('选择目标知识库','Select destination Knowledge collection')}
      ref={node=>{if(node&&!node.open)node.showModal();}}
      onCancel={event=>{event.preventDefault();setCreationKind(null);}}>
      <form onSubmit={event=>{
        event.preventDefault();
        if(!pedias.some(pedia=>pedia.identity===creationOwner))return;
        requestCreation?.({kind:creationKind,owner:creationOwner});
        setCreationKind(null);
      }}>
        <h2>{knowledgeText('选择目标知识库','Select destination Knowledge collection')}</h2>
        <label>{knowledgeText('目标知识库','Destination Knowledge collection')}<FixedSelect autoFocus required value={creationOwner} onChange={event=>setCreationOwner(event.target.value)}>
          <option value="" disabled>请选择</option>
          {pedias.map(pedia=><option key={pedia.identity} value={pedia.identity}>{pedia.name}</option>)}
        </FixedSelect></label>
        <div className="workspace-remove-actions">
          <Button type="button" onClick={()=>setCreationKind(null)}>取消</Button>
          <Button type="submit" disabled={!creationOwner}>确认</Button>
        </div>
      </form>
    </dialog>}
    {deleted[deletedLookup]&&<p role="status">{deletedLookup} · 条目已删除</p>}
    {filter.controls(relatedTerms,{valid:'有效',questionable:'存疑'},entryType==='frontier'?'搜索前沿题目和范围':entryType==='term'?'搜索名称、别名和释义':'搜索题干和解答',
      <label>追踪中<FixedSelect aria-label="追踪中" value={tracking} onChange={event=>setTracking(event.target.value)}>
        <option value="all">全部</option><option value="yes">是</option><option value="no">否</option></FixedSelect></label>,
      <SegmentedChoice label="类型" value={entryType} options={[['term','术语'],['question','问答'],['frontier','前沿']]} onChange={value=>{setEntryType(value);closeDetail();}}/>,entryType==='frontier')}
    <div hidden={entryType!=='frontier'}>{renderFrontiers((text,status,ids,tracked)=>matchesTracking(tracked)&&filter.matches(text,status,ids,true),frontierCreate,frontierLookup,showLocal,localOwner)}</div>
    {entryType==='frontier'?otherPedias.length>0&&<ResultCards wide label={knowledgeText('其他知识库前沿结果','Frontiers in other Knowledge collections')}>
      {otherPedias.flatMap(pedia=>{
        const {terms,frontiers}=otherPediaEntries[pedia.identity];
        return frontiers.filter(row=>row.status!=='deleted'&&matchesTracking(row.tracked??(row.status==='following'))&&
          filter.matches(termLinkLabels(row.question+' '+row.description,terms),row.status,row.term_ids||[],true))
          .map(row=><FrontierResult key={pedia.identity+row.frontier_id} item={row} terms={terms}
            ownerName={scope?undefined:pedia.name} selected={false}
            onOpen={()=>openOwnedEntry?.('frontier',row.frontier_id,pedia.identity)}/>);
      })}
    </ResultCards>:entryType==='term'?<ResultCards label={knowledgeText('知识库术语结果','Knowledge term results')}>{showLocal&&visibleTerms.map(term=><ResultCard key={term.card_id} status={localOwner}
      entry={filterState(term)} title={term.title} summary={[term.content,term.aliases?.join('、')].filter(Boolean).join('\n')} selected={!!detailHost && termRequest?.kind==='open' && termRequest.id===term.card_id}
      onOpen={()=>editTerm(term)}/>)}{otherPedias.flatMap(pedia=>otherPediaEntries[pedia.identity].terms
        .filter(matchesTerm)
        .map(term=><ResultCard key={pedia.identity+term.card_id} status={scope?undefined:pedia.name}
          entry={filterState(term)} title={term.title} summary={[term.content,term.aliases?.join('、')].filter(Boolean).join('\n')}
          selected={false} onOpen={()=>openOwnedEntry?.('term',term.card_id,pedia.identity)}/>))}</ResultCards>:<ResultCards wide label={knowledgeText('知识库问题结果','Knowledge question results')}>{showLocal&&visibleQuestions.map(row=><ResultCard key={row.question_id} status={localOwner}
      entry={filterState(row)} title={<>{termLinkLabels(row.prompt,terms,deleted)} <TestTag tags={row.tags}/></>}
      summary={termLinkLabels(row.answer,terms,deleted)} selected={!!detailHost && row.question_id===question?.question_id}
      onOpen={()=>start(row)}/>)}{otherPedias.flatMap(pedia=>{
      const {terms,questions}=otherPediaEntries[pedia.identity];
      return questions.filter(row=>matchesQuestion(row,terms))
        .map(row=><ResultCard key={pedia.identity+row.question_id} status={scope?undefined:pedia.name}
          entry={filterState(row)} title={<>{termLinkLabels(row.prompt,terms)} <TestTag tags={row.tags}/></>}
          summary={termLinkLabels(row.answer,terms)} selected={false}
          onOpen={()=>openOwnedEntry?.('question',row.question_id,pedia.identity)}/>);
    })}</ResultCards>}
    {detailHost&&createPortal(<>{detail&&pediaName&&<p>{pediaName}</p>}{detail}{error&&<p role="alert">{error}</p>}</>,detailHost)}
  </section>
  {pedias.length>0&&<>
    <Button type="button" variant="primary" aria-label="新建条目" title="新建条目" className="pedia-create-trigger"
      popoverTarget={createMenuId} disabled={waiting||!!creation}>
      <svg aria-hidden="true" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round"><path d="M12 5v14M5 12h14"/></svg>
    </Button>
    <div id={createMenuId} ref={createMenu} popover="auto" className="pedia-create-popup">
      {([['term','新建术语'],['question','新建问答'],['frontier','新建前沿']] as const).map(([kind,label])=>
        <Button key={kind} type="button" value={kind} onClick={()=>{
          createMenu.current?.hidePopover();
          requestEntry(kind);
        }}>{label}</Button>)}
    </div>
  </>}
  </>;
}
