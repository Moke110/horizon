import {SourceAddressField} from './library/SourceAddressField';
import {ModelServices} from './settings/ModelServices';
import {StorageUpgradeDialog} from './settings/StorageUpgradeDialog';
import {CreateWorkspaceDialog} from './CreateWorkspaceDialog';
import {ConversationKnowledgeHistory,knowledgeEntryKey,type ConversationKnowledgeEntry} from './ConversationKnowledgeHistory';
import {ConversationTodos,todoLabel,type Todo} from './ConversationTodos';
import {ConversationQuestions,type QuestionRound} from './ConversationQuestions';
import {WorkspacePedias} from "./encyclopedia/WorkspacePedias";
import type {PediaRecord} from "./encyclopedia/PediaCatalog";
import {BrandMark,PrecisionSelect,usePrecision,type Precision} from './SeriousMode';
import type {TraceEvent} from './TurnActivity';
import {answerRows,applyActivity,restoreActivity,AppliedPediaUpdates,TurnActivity,type ChatMessage,type LiveActivity} from './TurnActivity';
import {ConversationHome,type HomeSuggestion} from './ConversationHome';
import {RetrieverPanel} from './settings/RetrieverPanel';
import {MigrationReviewCard,type MigrationReview} from './common/MigrationReviewCard';
import {knowledgeLabel,knowledgeText} from './encyclopedia/knowledgeLabel';
import {ModuleHeading} from './common/ModuleHeading';
import {PanelIcon, type PanelName} from './common/PanelIcon';

import {Button} from './common/elements/Button';
import {RichComposer} from './RichComposer';
import {cardMarkup,cardTarget,draftColors,type DraftColors} from './cardReference';
import {MainPanelDialog,MultilineInput,TextInput} from './common/elements/FormElements';
import {FixedSelect} from './common/elements/ChoiceElements';
import React,{useEffect,useState,useRef} from 'react';
import {createRoot} from 'react-dom/client';
import Markdown from 'react-markdown';
import './style.css';
import './serious-mode.css';
import './window-caption.css';
import './workspace-panels.css';
import {SchedulePanel,type Schedule} from './settings/SchedulePanel';
import {LibraryPanel} from './library/LibraryPanel';
import {ArchiveDocumentView,type ArchiveDocument,type ArchiveSource} from './library/ArchiveSourcesPanel';
import {ArchiveReportView,assessmentBases,assessmentDecisions,type ArchiveReport,type ArchiveReportOriginal} from './library/ArchiveReportsPanel';
import {MaterialsPanel,type MaterialSummary,type MaterialPackage} from './library/MaterialsPanel';
import {KnowledgePanel,type FrontierSummary,type Frontier,type FrontierViewEvent,type FrontierCommandError} from './encyclopedia/KnowledgePanel';
import {KnowledgeCardPanel,type CardSummary,type KnowledgeCard,type CardViewEvent,type CardCommandError} from './encyclopedia/KnowledgeCardPanel';
import {ThemePanel,type ThemeSummary,type Theme,type ThemeViewEvent,type ThemeCommandError} from './encyclopedia/ThemePanel';
import {FrontierTracking,FrontierResult} from './encyclopedia/FrontierTracking';
import {BulletinBoard,type BulletinLink} from './encyclopedia/BulletinBoard';
import {convergenceLabel,type Convergence} from './encyclopedia/ConvergenceSelect';
import type {PediaEntries} from './encyclopedia/HpediaPanel';
import {type PediaEditorRequest,HpediaPanel,TermResult,QuestionResult,QuestionContents,TermContents,type Question} from './encyclopedia/HpediaPanel';
import {KnowledgeWorkbench} from './encyclopedia/KnowledgeWorkbench';
import {EditorReportView,type ReportVersion} from './library/EditorReports';
import {CleanupEntries,TestCleanupPanel,TestTag,type CleanupPlan} from './library/TestCleanupPanel';
import {FeishuSetup} from './settings/FeishuSetup';
import {type SkillRegistryState} from './settings/SkillSettings';
type Child={child_id:string;session_id:string;parent_session_id:string;role:string;input_version:number;status:string;artifact_ref:string;result?:string;error?:string};
type TermConfirmation={entity?:'question'|'source'|'report'|'frontier'|'progress'|'test_cleanup';operation_id:string;status:string;expires_at:number;changes:[string,Record<string,unknown>][];summaries?:string[];cleanup?:CleanupPlan;error?:{code:string;message:string}};

function TermConfirmationCard({card,decide,terms=[],sources=[]}:{card:TermConfirmation;terms?:CardSummary[];sources?:ArchiveSource[];decide:(choice:'confirm'|'reject')=>void}){
  const [elapsed,setElapsed]=useState(false);
  useEffect(()=>{
    if(card.status!=='pending')return;
    const delay=card.expires_at*1000-Date.now();
    if(delay<=0){setElapsed(true);return;}
    const timer=window.setTimeout(()=>setElapsed(true),delay);
    return ()=>window.clearTimeout(timer);
  },[card.status,card.expires_at]);
  const status=elapsed&&card.status==='pending'?'expired':card.status;
  const labels:Record<string,string>={aliases:'别名',sources:'来源',relations:'关系',term_ids:'关联术语',
    validity:'状态',tracked:'追踪中',questionable:'存疑',convergence:'收敛状态',reason:'修改理由',decision:'重评状态',basis:'依据类别',evidence:'重评证据',summary:'简介',source_address:'来源网页/文件地址',source_files:'缓存原件',file_id:'缓存原件',document_id:'文档 ID',report_id:'报道 ID',sha256:'SHA-256',label:'来源说明',covered_docs:'被报道文档',url:'原始链接',material_id:'原文文件',source_ids:'资料库来源',status:'关注状态',scope:'研究范围',hard_constraints:'硬约束'};
  const fieldText=(field:string,value:unknown)=>{
    if(field==='term_ids'&&Array.isArray(value))return value.map(id=>terms.find(term=>term.card_id===id)?.title??id).join('、');
    if(field==='validity') return value==='questionable'?'存疑':'有效';
    if(field==='tracked') return value?'是':'否';
    if(field==='decision'&&typeof value==='string')return assessmentDecisions[value]??value;
    if(field==='basis'&&typeof value==='string')return assessmentBases[value]??value;
    if(typeof value==='object'&&value){
      const row=value as Record<string,unknown>;
    }
    return typeof value==='string'?value:JSON.stringify(value);
  };
  const previewText=(value:unknown)=>typeof value==='string'?value.replace(
    /\[\[term:([^\[\]\s]+)\]\]/g,(_,id:string)=>terms.find(term=>term.card_id===id)?.title??'术语'):'';
  return <article className="assistant" aria-label={card.entity==='question'?knowledgeText('知识库问题变更确认','Knowledge question change confirmation'):card.entity==='source'?'来源变更确认':card.entity==='report'?(card.changes[0]?.[0]==='assess'?'报道重评确认':'报道入库确认'):card.entity==='frontier'?'前沿变更确认':card.entity==='progress'?'进展变更确认':card.entity==='test_cleanup'?'测试内容清理确认':'术语变更确认'}>
    <div className="author">{card.entity==='source'||card.entity==='report'?'资料库':card.entity==='test_cleanup'?'测试内容清理':'知识库'}</div>
    {card.cleanup&&<CleanupEntries plan={card.cleanup}/>}
    {card.changes.map(([action,change],index)=>{
      const report=action==='import'&&card.entity==='report' ? change.report as ArchiveReport|undefined : undefined;
      const fields=report?{report_id:report.report_id,
          sha256:report.sha256,summary:report.summary,covered_docs:report.covered_docs}:change;
      const actionLabel=action==='import'?(report?'导入报道':'已停用的来源请求'):
        ({create:'新增',register:'登记文档',restore:'恢复原文',replace:'发布更正报道',assess:'重评可信度',update:'修改',archive:'归档',delete:'删除'} as Record<string,string>)[action];
      return <div key={index}>
      <strong>{actionLabel} {previewText(card.summaries?.[index]??change.prompt??change.title??change.question??change.question_id??change.card_id??sources.find(source=>source.source_id===change.source_id)?.title??change.source_id??change.progress_id??change.frontier_id)}</strong> {change.test_data===true&&<TestTag tags={['测试']}/>}
      {card.entity!=='progress'&&previewText(change.answer??change.content)&&<p>{previewText(change.answer??change.content)}</p>}
      {action==='replace'&&<p>取代的报道 ID {fieldText('report_id',change.replaces_report_id)}</p>}
      <dl>{Object.entries(fields).filter(([field,value])=>field in labels&&value!=null).map(([field,value])=><React.Fragment key={field}>
        <dt>{labels[field]}</dt><dd>{field==='convergence'?convergenceLabel(value as Convergence,card.entity==='question'?'question':'term'):fieldText(field,value)}</dd>
      </React.Fragment>)}</dl>
    </div>;})}
    {card.error&&<p role="alert">{card.error.message}</p>}
    {status==='pending'?<div className="confirmation-actions">
      <Button type="button" onClick={()=>decide('confirm')}>确认</Button>
      <Button type="button" onClick={()=>decide('reject')}>取消</Button>
    </div>:<p>{({confirmed:'已确认',rejected:'已取消',expired:'已过期',returned:'已退回',revising:'正在复审',cancelled:'已取消'} as Record<string,string>)[status]}</p>}
  </article>;
}
type Chat={question_round?:QuestionRound;todos?:Todo[];task_id:string;precision?:Precision;version:number;title:string;messages:ChatMessage[]};
declare global {interface Window {horizon:{send:(c:unknown)=>void;subscribe:(f:(e:any)=>void)=>()=>void}}}
const childRoleLabel=(role:string)=>role;
function App(){
const [state,setState]=useState<{conversation_knowledge_history?:ConversationKnowledgeEntry[];busy_task_id?:string;archive_identity?:string;archived_chats?:Pick<Chat,"task_id"|"title">[];workspace?:string;workspace_pedias?:Record<string,string[]>;workspace_names?:Record<string,string>;unconnected_pedias?:{identity:string;name:string}[];workspaces?:string[];workspace_sessions?:Record<string,{task_id:string;title:string;archived:boolean}[]>;pedia_identity?:string;pedias?:PediaRecord[];other_pedia_entries?:Record<string,PediaEntries>;active_pedia_ids?:string[];pedia_references?:{kind:string;identity:string;id:string;title:string}[];hpedia_deleted?:Record<string,string>;migration_reviews?:MigrationReview[];archive_sources?:ArchiveSource[];archive_reports?:ArchiveReport[];materials?:(MaterialSummary&{version?:number})[];frontiers?:FrontierSummary[];cards?:CardSummary[];questions?:Question[];bulletin_links?:BulletinLink[];term_confirmations?:TermConfirmation[];gui_term_confirmations?:TermConfirmation[];themes?:ThemeSummary[];deliveries?:{delivery_id:string;version:number;status:string;attempts:unknown[];receipts:unknown[];checked?:boolean}[];delivery_enabled?:boolean;schedules?:Schedule[];trace?:TraceEvent[];draft_precision?:Precision;chats:Chat[];current:number;busy:boolean;model:string;provider:string;turns:{turn_id:string;status:string;version:number;error?:string;failure?:{category:string;retryable:boolean;attempts:number;message:string}}[];children:Child[];configured:boolean;configuring:boolean;model_services?:{provider:string;url:string}[];providers:{id:string;label:string;url:string}[];models:string[]}>({chats:[],current:0,busy:false,model:'',provider:'',turns:[],children:[],configured:false,configuring:false,providers:[],models:[]});
const [skillSettings,setSkillSettings]=useState(false);
const [skillRegistry,setSkillRegistry]=useState<SkillRegistryState>();
useEffect(()=>{
  const unsubscribe=window.horizon.subscribe(event=>{
    if(event.kind==='skill_registry')setSkillRegistry(event.data);
  });
  return unsubscribe;
},[]);
const [composerDraft,setComposerDraft]=useState({text:'',colors:{} as DraftColors});
const {text,colors}=composerDraft;
const setText=(update:string|((value:string)=>string))=>setComposerDraft(previous=>{
  const next=typeof update==='string'?update:update(previous.text);
  return next===previous.text?previous:{text:next,colors:draftColors(next,previous.colors)};
});
const [live,setLive]=useState<LiveActivity|null>(null),[tab,setTab]=useState('chat'),[settings,setSettings]=useState(false);
type WarningAction = {label:string;run:()=>void};
type Warning = {message:string;operationId?:string;action?:WarningAction};
const [warnings,setWarnings]=useState<Warning[]>([]);
const seenWarnings=useRef(new Map<string,Set<string>>());
function setNotice(message:string,operationId?:string,action?:WarningAction){
  if(!message)return;
  if(operationId){
    const seen=seenWarnings.current.get(operationId)??new Set<string>();
    if(seen.has(message))return;
    seen.add(message);
    seenWarnings.current.set(operationId,seen);
    if(seenWarnings.current.size>256)seenWarnings.current.delete(seenWarnings.current.keys().next().value!);
  }
  setWarnings(current=>!operationId&&current.some(item=>!item.operationId&&item.message===message)?current:[...current,{message,operationId,action}]);
}
const warning=warnings[0];
const dismissWarning=()=>setWarnings(current=>current.slice(1));
type OwnedPediaLink = {owner:string;id:string} & (
  {kind:'term';entry:KnowledgeCard} | {kind:'question';entry:Question;terms:CardSummary[]} |
  {kind:'frontier';entry:Frontier;progress:{progress_id:string;title?:string;content?:string;summary?:string;source_ids?:string[]}[]}
);
const [ownedPediaLink,setOwnedPediaLink]=useState<OwnedPediaLink|null>(null);
const pendingPediaLink=useRef<{request:string;panel:'bulletin'|'hpedia'}|null>(null);
const [homeEntry,setHomeEntry]=useState<BulletinLink|null>(null);
const [boardLink,setBoardLink]=useState<BulletinLink|null>(null);
const [navCollapsed,setNavCollapsed]=useState(false);
const [aboutOpen,setAboutOpen]=useState(false);
const [archiveConfirmation,setArchiveConfirmation]=useState<{task_id:string;workspace:string}|null>(null);
const [collapsed,setCollapsed]=useState<Record<string,boolean>>({});
const [onlyArchived,setOnlyArchived]=useState<Record<string,boolean>>({});

const [removingGroup,setRemovingGroup]=useState('');
const [workspaceCopy,setWorkspaceCopy]=useState<{original:string;copy:string}|null>(null);
useEffect(()=>window.horizon.subscribe(event=>{
  if(event.kind==='workspace_copy_detected')setWorkspaceCopy(event.data);
}),[]);
useEffect(()=>{
  if(workspaceCopy && state.workspace===workspaceCopy.copy)setWorkspaceCopy(null);
},[state.workspace,workspaceCopy]);
const groups=state.workspaces?.length?state.workspaces:(state.chats.length?[state.workspace||'']:[]);

const [sessionSearchOpen,setSessionSearchOpen]=useState(false);
const [sessionQuery,setSessionQuery]=useState('');
const sessionSearchButton=useRef<HTMLButtonElement>(null);
const sessionNeedle=sessionQuery.trim().toLocaleLowerCase();

const requestedSource=useRef<string|null>(null);
const requestedReport=useRef<string|null>(null);
const [archiveReport,setArchiveReport]=useState<ArchiveReportOriginal|null>(null);
const [sourceUrl,setSourceUrl]=useState<string|null>(null);

const [archiveDocument,setArchiveDocument]=useState<ArchiveDocument|null>(null);
const [selectedMaterial,setSelectedMaterial]=useState<MaterialPackage|null>(null);
const [detail,setDetail]=useState<'material'|'report'|'archive-document'|'archive-report'|'source-url'|'frontier'|'owned-pedia'|null>(null);
const editingArchiveDocument=detail==='archive-document';
const requestedMaterial=useRef<string|null>(null);
const detailLauncher=useRef<HTMLElement|null>(null);
const restoreComposer=useRef<(()=>void)|null>(null);
const dismissDetail=()=>{
  const restore=restoreComposer.current;
  restoreComposer.current=null;
  setHomeEntry(null);closeDetail();
  requestAnimationFrame(restore??(()=>detailLauncher.current?.focus()));
};
const closeDetail=()=>{

  const active=document.activeElement;
  if(active instanceof HTMLElement && active.matches('button,a,[role=button]') && !active.closest('.gui-dialog-layer')){
    detailLauncher.current=active;
  }
  pendingPediaLink.current=null;setOwnedPediaLink(null);setBoardLink(null);setSelectedMaterial(null);setSelectedVersion(null);requestedMaterial.current=null;requestedSource.current=null;requestedReport.current=null;setArchiveReport(null);setDetail(null);setSourceUrl(null);setArchiveDocument(null);};
const [selectedVersion,setSelectedVersion]=useState<ReportVersion|null>(null);

const [frontierView,setFrontierView]=useState<Frontier|null>(null),[frontierViewEvent,setFrontierViewEvent]=useState<FrontierViewEvent|null>(null),[frontierError,setFrontierError]=useState<FrontierCommandError|null>(null);
const [cardView,setCardView]=useState<KnowledgeCard|null>(null),[cardViewEvent,setCardViewEvent]=useState<CardViewEvent|null>(null),[cardError,setCardError]=useState<CardCommandError|null>(null);
const [themeView,setThemeView]=useState<Theme|null>(null),[themeViewEvent,setThemeViewEvent]=useState<ThemeViewEvent|null>(null),[themeError,setThemeError]=useState<ThemeCommandError|null>(null);
const pending=useRef<Record<string,typeof composerDraft>>({});
const bottom=useRef<HTMLDivElement>(null);
const send=window.horizon.send;
const [creatingWorkspace,setCreatingWorkspace]=useState(false);
useEffect(()=>{const unsubscribe=window.horizon.subscribe(e=>{if(e.kind==='archive_confirmation')setArchiveConfirmation(e.data);if(e.kind==='workspace_selected')send({action:'select_workspace',path:e.data});if(e.kind==='archive_report'&&e.data.report.report_id===requestedReport.current){setArchiveReport(e.data);setDetail('archive-report');}if(e.kind==='archive_document'&&e.data.document.source_id===requestedSource.current){setArchiveDocument(e.data);setDetail('archive-document');}if(e.kind==='archive_source_url'&&e.data.source_id===requestedSource.current){setSourceUrl(e.data.url);setDetail('source-url');}if(e.kind==='material_package' && requestedMaterial.current && (!e.data || e.data.material_id===requestedMaterial.current)){setSelectedMaterial(e.data);setDetail(e.data?'material':null);}if(e.kind==='frontier_view'){setFrontierView(e.data);setFrontierViewEvent({source:'view',operation_id:e.data?.operation_id,nonce:crypto.randomUUID()});setFrontierError(null);}if(e.kind==='card_view'){setCardView(e.data);setCardViewEvent({source:'view',operation_id:e.data?.operation_id,nonce:crypto.randomUUID()});setCardError(null);}if(e.kind==='theme_view'){setThemeView(e.data);setThemeViewEvent({source:'view',operation_id:e.data?.operation_id,nonce:crypto.randomUUID()});setThemeError(null);}if(e.kind==='trace'){setState(prev=>prev.chats[prev.current]?.task_id===e.data.task_id&&!prev.trace?.some(row=>row.sequence===e.data.sequence)?{...prev,trace:[...(prev.trace||[]),e.data]}:prev);}if(e.kind==='state'){setState(e.data);if(e.data.busy)pending.current={};if(!e.data.busy)setLive(null);} if(e.kind==='agent'){if(e.data.type==='retry')setNotice(`请求暂时失败，正在重试 ${e.data.attempt}/3，等待 ${Math.ceil(e.data.delayMs/1000)} 秒`);if(e.data.turn_id && ['text','tool_call','tool_result'].includes(e.data.type))setLive(previous=>applyActivity(previous,e.data));}if(e.kind==='command_error'){setNotice(e.data.code==='unfinished_turn'?'请先继续或放弃未完成的轮次，再发送新消息。':e.data.message,e.data.operation_id);setFrontierError({operation_id:e.data.operation_id,code:e.data.code,message:e.data.message});setCardError({operation_id:e.data.operation_id,code:e.data.code,message:e.data.message,details:e.data.details});setThemeError({operation_id:e.data.operation_id,code:e.data.code,message:e.data.message,details:e.data.details});const saved=pending.current[e.data.operation_id];if(saved!==undefined){setComposerDraft(current=>current.text?current:saved);delete pending.current[e.data.operation_id];}}if(e.kind==='notice')setNotice(e.data);});send({action:'ready'});return unsubscribe;},[]);
useEffect(()=>{bottom.current?.scrollIntoView({behavior:'smooth'});},[live,state.chats,tab]);
const modelOpener=useRef<HTMLElement|null>(null);
useEffect(()=>{
  if(settings)return;
  const opener=modelOpener.current;
  if(opener?.isConnected)opener.focus();
  modelOpener.current=null;
},[settings]);
const openSettings=(menuOpener?:HTMLElement)=>{
  const active=document.activeElement;
  modelOpener.current=menuOpener || (active instanceof HTMLElement && active!==document.body && !active.closest('[role=menu]') && active.checkVisibility()
    ? active : document.querySelector('button.settings'));
  setSettings(true);};
useEffect(()=>window.horizon.subscribe(event=>{
  if(event.kind==='open_settings') openSettings();
}),[state.provider,state.providers]);
const [appearance,setAppearance]=useState('system');
const [librarySettings,setLibrarySettings]=useState(false);
const libraryRows = [['archive', '资料库']] as const;
const [libraryDirectories,setLibraryDirectories]=useState<Record<string,string>>({});
const [libraryLocationError,setLibraryLocationError]=useState('');
const [pediaViewKey,setPediaViewKey]=useState(0);
const [pediaScope,setPediaScope]=useState('');
const [pediaCreation,setPediaCreation]=useState<PediaEditorRequest|null>(null);
const browsingForCreation=useRef(false);
const requestPediaCreation=(request:PediaEditorRequest)=>{
  closeDetail();
  setPediaCreation(request);
  if(request.owner!==state.pedia_identity){
    browsingForCreation.current=true;
    send({action:'pedia_browse',identity:request.owner});
  }
};
useEffect(()=>window.horizon.subscribe(event=>{
  if(event.kind==='pedia_missing'){
    const {identity,path,reason}=event.data;
    setNotice(reason+'：'+path,undefined,{label:'移除此知识库',run:()=>send({action:'pedia_forget_missing',owner:identity})});
  }
  if(event.kind==='pedia_forgotten'){
    setPediaScope('');
    setTab('hpedia');
  }
  if((event.kind==='pedia_catalog_error'||event.kind==='pedia_missing')&&browsingForCreation.current){
    browsingForCreation.current=false;
    setPediaCreation(null);
    setHomeEntry(null);
  }
  if(event.kind==='storage_locations'){
    setLibraryDirectories(Object.fromEntries(libraryRows.filter(([kind])=>event.data[kind]).map(([kind])=>[kind,event.data[kind].path])));
    setLibraryLocationError('');
    if(event.data.changed==='archive')closeDetail();
    if(event.data.changed==='pedia'){
      closeDetail();
      if(!browsingForCreation.current)setPediaViewKey(current=>current+1);
      browsingForCreation.current=false;
      setFrontierView(null);
      setCardView(null);
      setFrontierViewEvent(null);
      setCardViewEvent(null);
    }
  }
  if(event.kind==='storage_directory_selected')setLibraryDirectories(current=>({...current,[event.data.kind]:event.data.path}));
  if(event.kind==='storage_location_error')setLibraryLocationError(event.data);
  if(event.kind==='pedia_catalog_error'){
    browsingForCreation.current=false;
    setPediaCreation(null);
  }
}),[]);
useEffect(()=>{
  const unsubscribe=window.horizon.subscribe(event=>{if(event.kind==='appearance')setAppearance(event.data);});
  window.horizon.send({action:'appearance_get'});
  return unsubscribe;
},[]);
const chat=state.chats[state.current];
const workspaceName=state.workspace_names?.[state.workspace ?? ''] ||
  state.workspace?.split(/[\\/]/).filter(Boolean).at(-1) || '工作区';
const precision=usePrecision(chat,appearance,send,state.draft_precision);
const currentActivity=React.useMemo(()=>restoreActivity(state.turns?.find(turn=>turn.status==='running'),state.trace||[],live),[state.turns,state.trace,live]);

const todos = chat?.todos || [];
const conversationOpen=['chat','todos','knowledge-history'].includes(tab);
const [historyEntry,setHistoryEntry]=useState<string|null>(null);
const insertCard=useRef<((target:string,markup:string)=>void)|null>(null);
type DraftFile={id:string;name:string;preview:string|null};
const [draftFiles,setDraftFiles]=useState<DraftFile[]>([]);
const [fileSubmission,setFileSubmission]=useState('');
const fileRequest=useRef(new Map<string,{owner:string;files:DraftFile[]}>());
const owner=JSON.stringify([state.workspace,chat?.task_id??null]);
const draftOwner=useRef(owner);
const savedDrafts=useRef(new Map<string,{text:string;files:DraftFile[];colors:DraftColors}>());
const filePicker=useRef('');
const draftLoad=useRef('');
const [loadedDraft,setLoadedDraft]=useState('');
const draftLoading=Boolean(state.workspace && loadedDraft!==owner);
const savedDraft=useRef<{owner:string;text:string;files:string}>({owner:'',text:'',files:''});
useEffect(()=>{
  if(!state.workspace)return;
  const id=crypto.randomUUID();
  draftLoad.current=id;
  send({action:'load_composer_draft',workspace:state.workspace,task_id:chat?.task_id??null,id});
},[owner]);
useEffect(()=>{
  if(!state.workspace || loadedDraft!==owner)return;
  const files=draftFiles.map(file=>file.id);
  const fingerprint=JSON.stringify([files,colors]);
  if(savedDraft.current.owner===owner && savedDraft.current.text===text && savedDraft.current.files===fingerprint)return;
  savedDraft.current={owner,text,files:fingerprint};
  send({action:'save_composer_draft',workspace:state.workspace,task_id:chat?.task_id??null,text,colors,attachmentIds:files});
},[owner,loadedDraft,text,draftFiles,colors]);
const chooseFiles=()=>{
  if(draftLoading)return;
  filePicker.current=crypto.randomUUID();
  send({action:'choose_chat_files',requestId:filePicker.current,workspace:state.workspace,task_id:chat?.task_id??null});
};
React.useLayoutEffect(()=>{
  if(owner===draftOwner.current)return;
  if(text || draftFiles.length)savedDrafts.current.set(draftOwner.current,{text,files:draftFiles,colors});
  else savedDrafts.current.delete(draftOwner.current);
  draftOwner.current=owner;
  setLoadedDraft('');
  const restored=savedDrafts.current.get(owner);
  savedDrafts.current.delete(owner);
  filePicker.current='';pending.current={};
  setDraftFiles(restored?.files || []);setFileSubmission('');setComposerDraft({text:restored?.text || '',colors:restored?.colors || {}});
},[owner]);
const fileMarkup=(file:DraftFile)=>'['+file.name.replace(/([\\\[\]])/g,'\\$1')+'](#horizon-file/'+file.id+')';
useEffect(()=>window.horizon.subscribe(event=>{
  if(event.kind==='composer_draft'){
    if(event.data.id!==draftLoad.current)return;
    const {workspace,task_id,text,files}=event.data as {workspace:string;task_id:string|null;text:string;files:DraftFile[]};
    const key=JSON.stringify([workspace,task_id]);
    if(key!==draftOwner.current)return;
    if(!event.data.error){
      const colors=draftColors(text,event.data.colors||{});
      savedDraft.current={owner:key,text,files:JSON.stringify([files.map(file=>file.id),event.data.colors||{}])};
      setComposerDraft({text,colors});setDraftFiles(files);
    }else{
      setNotice(event.data.error);
    }
    setLoadedDraft(key);
    return;
  }
  if(event.kind==='chat_files_selected'){
    const added=event.data as DraftFile[];
    if(!filePicker.current || event.requestId!==filePicker.current){
      for(const file of added)window.horizon.send({action:'discard_chat_file',id:file.id});
      return;
    }
    filePicker.current='';
    setDraftFiles(files=>[...files,...added]);
    const links=added.filter(file=>!file.preview).map(fileMarkup);
    if(added.length)setText(value=>[value,...links].filter(Boolean).join(' '));
  }
  const operation=event.kind==='attachments_accepted'?event.data:event.data?.operation_id;
  const request=fileRequest.current.get(operation);
  if(!request)return;
  if(event.kind==='attachments_accepted'){
    for(const file of request.files)window.horizon.send({action:'discard_chat_file',id:file.id});
    fileRequest.current.delete(operation);
    if(request.owner!==draftOwner.current){savedDrafts.current.delete(request.owner);return;}
    setDraftFiles(files=>files.filter(item=>!request.files.some(sent=>sent.id===item.id)));
    setText('');setFileSubmission('');
  }
  if(event.kind==='command_error'){
    fileRequest.current.delete(operation);
    if(request.owner===draftOwner.current)setFileSubmission('');
  }
}),[]);
const removeFile=(file:DraftFile)=>{
  setText(value=>value.replace(fileMarkup(file),''));
  setDraftFiles(files=>files.filter(item=>item.id!==file.id));
  window.horizon.send({action:'discard_chat_file',id:file.id});
};
const updateComposerText=(value:string)=>{
  if(draftLoading)return;
  const removed=draftFiles.filter(file=>!file.preview && !value.includes(fileMarkup(file)));
  if(removed.length){
    for(const file of removed)window.horizon.send({action:'discard_chat_file',id:file.id});
    setDraftFiles(files=>files.filter(file=>!removed.some(item=>item.id===file.id)));
  }
  setText(value);
};
const newDraft=(workspace?:string)=>{
  if(!workspace||workspace===state.workspace){
    for(const file of draftFiles)send({action:'discard_chat_file',id:file.id});
    setDraftFiles([]);setText('');pending.current={};
  }
  send({action:'new',workspace,operation_id:crypto.randomUUID()});navigate('chat');
};
const homeLinks=(state.bulletin_links || []).filter(card=>card.owner && state.active_pedia_ids?.includes(card.owner));
const composerMessage=useRef<(()=>string)|null>(null);
const submit=()=>{if((!text.trim()&&!draftFiles.length)||state.busy||state.configuring||fileSubmission||draftLoading)return;setLive(null);const operation_id=crypto.randomUUID();pending.current[operation_id]=composerDraft;if(draftFiles.length){fileRequest.current.set(operation_id,{owner,files:draftFiles});setFileSubmission(operation_id);}send({action:'send',workspace:state.workspace,task_id:chat?.task_id??null,draft:!chat,attachmentIds:draftFiles.map(file=>file.id),text:composerMessage.current?.()??text,operation_id,expected_version:state.chats[state.current]?.version||1});if(!draftFiles.length)setText('');};
const navigate=(next:string)=>{setHomeEntry(null);closeDetail();setTab(next);};
const requestOwnedEntry=(kind:string,id:string,owner:string,panel:'bulletin'|'hpedia')=>{
  if(kind==='term'||kind==='question'||kind==='frontier'){
    if(panel==='bulletin')setTab('hpedia');
    requestPediaCreation({kind,id,owner});
    return;
  }
  closeDetail();
  const request=crypto.randomUUID();
  pendingPediaLink.current={request,panel};
  send({action:'pedia_link_open',owner,kind,id,request});
};
const openCard=(target:string,restore?:()=>void)=>{
  const [,kind,id,owner]=target.split('/');
  const disconnected=state.unconnected_pedias?.find(pedia=>pedia.identity===owner);
  if(disconnected){
    setNotice(`知识库「${disconnected.name}」未连接。`);
    return;
  }
  if(restore && (kind==='term'||kind==='question'||kind==='frontier')){
    const identity=owner||state.pedia_identity;
    const item=state.pedia_references?.find(row=>row.identity===identity && row.kind===kind && row.id===id)
      ?? state.bulletin_links?.find(row=>row.owner===identity && row.kind===kind && row.id===id);
    if(!item){setNotice('所引用的卡片已不可用。');return;}
    closeDetail();
    restoreComposer.current=restore;
    setHomeEntry({kind,id,owner:identity,title:item.title,summary:'',term_ids:[]});
    if(owner && owner!==state.pedia_identity){browsingForCreation.current=true;send({action:'pedia_browse',identity:owner});}
    if(kind==='frontier')setDetail('frontier');
    return;
  }
  if(owner && owner!==state.pedia_identity){
    if(!state.pedias?.some(pedia=>pedia.identity===owner)){setNotice(knowledgeText('原知识库条目不可用。','The original Knowledge entry is unavailable.'));return;}
    requestOwnedEntry(kind,id,owner,'bulletin');
    return;
  }
  setOwnedPediaLink(null);
  let link=state.bulletin_links?.find(card=>card.kind===kind && card.id===id && card.owner===state.pedia_identity);
  if (!link) {
    const term=kind==='term' && state.cards?.find(row=>row.card_id===id);
    const question=kind==='question' && state.questions?.find(row=>row.question_id===id);
    const frontier=kind==='frontier' && state.frontiers?.find(row=>row.frontier_id===id);
    if(term) link={kind:'term',id,title:term.title,summary:term.content||'',term_ids:[]};
    if(question) link={kind:'question',id,title:question.prompt,summary:question.answer,term_ids:question.term_ids};
    if(frontier) link={kind:'frontier',id,title:frontier.question,summary:frontier.description,term_ids:frontier.term_ids||[]};
  }
  if(!link){setNotice('所引用的卡片已不可用。');return;}
  navigate('bulletin');setBoardLink(link);
  if(link.kind==='frontier')setDetail('frontier');
};
useEffect(()=>window.horizon.subscribe(event=>{
  if(event.kind!=='pedia_link' || !pendingPediaLink.current || event.data.request!==pendingPediaLink.current.request)return;
  const {panel}=pendingPediaLink.current;
  pendingPediaLink.current=null;
  if(event.data.unavailable){setNotice(knowledgeText('原知识库条目不可用。','The original Knowledge entry is unavailable.'));return;}
  setTab(panel);
  setOwnedPediaLink(event.data);
  setDetail('owned-pedia');
}),[]);
const openArchiveSource=(source:ArchiveSource)=>{
  closeDetail();
  requestedSource.current=source.source_id;
  requestedMaterial.current=source.material_id;
  send({action:'source_open',source_id:source.source_id,task_id:chat?.task_id});
};
const openArchiveReport=(id:string)=>{closeDetail();requestedReport.current=id;send({action:'archive_report_open',report_id:id});};
const renderGuiConfirmation=(card:TermConfirmation)=><TermConfirmationCard key={card.operation_id} card={card} terms={state.cards||[]} sources={state.archive_sources||[]}
  decide={choice=>send({action:card.entity==='question'?'question_confirm':card.entity==='source'?'source_confirm':card.entity==='frontier'?'frontier_confirm':card.entity==='progress'?'progress_confirm':card.entity==='test_cleanup'?'test_cleanup_confirm':'card_confirm',operation_id:card.operation_id,choice})}/>;
const renderFrontiers=(matches:React.ComponentProps<typeof FrontierTracking>['matches'],createRequest:number,lookup?:React.ComponentProps<typeof FrontierTracking>['lookup'],showLocal=true,ownerName?:string,boardFrontier?:FrontierSummary)=><FrontierTracking workspaces={(state.workspaces||[]).filter(path=>state.workspace_pedias?.[path]?.includes(state.pedia_identity||'')).map(path=>({path,name:state.workspace_names?.[path]||path.split(/[\\/]/).pop()||path}))}
    onAddProgress={(workspace,id)=>{send({action:'frontier_agent_progress',workspace,pedia:state.pedia_identity,frontier_id:id,operation_id:crypto.randomUUID()});navigate('chat');}} ownerName={ownerName} detailOwner={state.pedias?.find(pedia=>pedia.identity===state.pedia_identity)?.name} deleted={state.hpedia_deleted} lookup={lookup} boardFrontier={boardFrontier} terms={state.cards||[]} matches={matches} createRequest={createRequest} frontiers={showLocal?state.frontiers||[]:[]} sources={state.archive_sources||[]} reports={state.archive_reports||[]} opened={detail==='frontier'||(tab==='chat'&&homeEntry?.kind==='frontier'&&homeEntry.owner===state.pedia_identity)} closeDetail={dismissDetail}
    renderReview={id=>{const card=state.gui_term_confirmations?.find(item=>item.operation_id===id);return card?renderGuiConfirmation(card):null;}}
    openDetail={()=>{closeDetail();setDetail('frontier');}} send={send} openSource={openArchiveSource} openReport={openArchiveReport}
    />;
const navigation:[PanelName,string][]=[
  ['materials','资料库'],['hpedia',knowledgeLabel()],
  ['bulletin','白板'],['retriever','信息源'],['schedules','自动任务'],
];
const refRow=(group:string,kind:string,id:string,title:string,owner:string|undefined)=>{
  const family=['term','question','frontier'].includes(kind)?'card':'library';
  return {group,id,title,target:'#horizon-'+family+'/'+kind+'/'+id+'/'+owner};
};
const references=['term','question','frontier'].flatMap(kind=>
  (state.pedia_references||[]).filter(row=>row.kind===kind)
    .map(row=>refRow('knowledge',kind,row.id,row.title,row.identity)));
const dialogEntry=tab==='bulletin'?boardLink:tab==='chat'&&homeEntry?.owner===state.pedia_identity?homeEntry:null;
const suggestions:HomeSuggestion[]=[];
for(const link of homeLinks){
  const local=link.owner===state.pedia_identity;
  const entries=local?{terms:state.cards??[],questions:state.questions??[],frontiers:state.frontiers??[]}:state.other_pedia_entries?.[link.owner!];
  if(!entries)continue;
  const ownerName=state.pedias?.find(p=>p.identity===link.owner)?.name;
  const term=link.kind==='term'&&entries.terms.find(row=>row.card_id===link.id);
  const question=link.kind==='question'&&entries.questions.find(row=>row.question_id===link.id);
  const frontier=link.kind==='frontier'?entries.frontiers.find(row=>row.frontier_id===link.id):undefined;
  if(!term&&!question&&!frontier)continue;
  const target=cardTarget(link.kind,link.id,link.owner);
  const onOpen=()=>{
    closeDetail();
    setHomeEntry(link);
    if(!local){browsingForCreation.current=true;send({action:'pedia_browse',identity:link.owner});}
    if(frontier)setDetail('frontier');
  };
  suggestions.push({key:target,title:link.title,add:()=>insertCard.current?.(target,cardMarkup(link)),
    render:action=>term?<TermResult term={term} selected={false} onOpen={onOpen} action={action} status={ownerName}/>:
      question?<QuestionResult row={question} terms={entries.terms} deleted={local?state.hpedia_deleted:undefined} selected={false} onOpen={onOpen} action={action} status={ownerName}/>:
      <FrontierResult item={frontier!} terms={entries.terms} deleted={local?state.hpedia_deleted:undefined} selected={false} onOpen={onOpen} action={action} ownerName={ownerName}/>});
}
return <div className={'shell'+(navCollapsed?' navigation-collapsed':'')}>
  <div className="window-bar">
    <Button className="navigation-toggle" aria-controls="workspace-navigation" aria-expanded={!navCollapsed}
      aria-label={navCollapsed?'展开导航':'折叠导航'} onClick={()=>setNavCollapsed(value=>!value)}>
      <svg aria-hidden="true" width="20" height="20" viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.5">
        <rect x="2" y="3" width="16" height="14" rx="2.5"/><path d="M7 3v14"/>
      </svg>
    </Button>
    <Button className="application-menu-trigger" type="button" popoverTarget="application-menu">应用</Button>
    <div id="application-menu" popover="auto">
      <Button type="button" popoverTarget="application-menu" popoverTargetAction="hide" onClick={()=>setAboutOpen(true)}>关于Horizon</Button>
      <Button type="button" popoverTarget="application-menu" popoverTargetAction="hide" onClick={()=>send({action:'open_devtools'})}>开发者工具</Button>
    </div>
    {aboutOpen&&<MainPanelDialog title="Horizon版本" onCancel={()=>setAboutOpen(false)}><p>版本号：v1.0.0-beta.1</p></MainPanelDialog>}
  </div>
  <aside id="workspace-navigation">
    <div className="brand"><BrandMark active={precision.active} transition={precision.transition}/><span className="nav-label">HORIZON</span></div>
    <Button variant="primary" className="new" aria-label="新会话" title="新会话" disabled={state.busy||!!fileSubmission} onClick={()=>newDraft()}><PanelIcon name="chat"/><span className="nav-label">新会话</span></Button>
    <nav className="nav" aria-label="工作区">
      {navigation.map(([id,label])=><Button key={id} title={label} aria-label={label}
        aria-current={tab===id||undefined} onClick={()=>navigate(id)}>
        <span aria-hidden="true"><PanelIcon name={id}/></span><span className="nav-label">{label}</span>
      </Button>)}
    </nav>
    <div className="section"><span>工作区</span>
      <Button type="button" ref={sessionSearchButton} aria-label="搜索会话" aria-pressed={sessionSearchOpen}
        title="按标题搜索会话" onClick={()=>{setSessionSearchOpen(!sessionSearchOpen);setSessionQuery('');}}>
        <svg aria-hidden="true" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8"><circle cx="10" cy="10" r="6.5"/><path d="m15 15 6 6"/></svg>
      </Button><Button aria-label="打开工作区" title="打开已有工作区" onClick={()=>send({action:'choose_workspace'})}>
        <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 18V6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v2M3 18l3-7h16l-3 7H3Z"/></svg>
      </Button><Button aria-label="新建工作区" title="新建工作区" onClick={()=>setCreatingWorkspace(true)}><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M13 7H9L7 4H4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h15a2 2 0 0 0 2-2v-6M18 2v8m-4-4h8"/></svg></Button></div>
    {sessionSearchOpen&&!navCollapsed&&<TextInput className="session-search" autoFocus type="search" aria-label="按会话标题搜索" placeholder="搜索会话标题" value={sessionQuery} onChange={e=>setSessionQuery(e.target.value)}
      onKeyDown={e=>{if(e.key==='Escape'){e.preventDefault();setSessionSearchOpen(false);setSessionQuery('');sessionSearchButton.current?.focus();}}}/>}
    <div className="sessions workspace-groups">{groups.map(group=>{
      const name=state.workspace_names?.[group] || group.split(/[\\/]/).filter(Boolean).at(-1)||group||'工作区';
      const sessions=state.workspace_sessions?.[group]??(group===(state.workspace||'')?[...state.chats.map(c=>({...c,archived:false})),...(state.archived_chats??[]).map(c=>({...c,archived:true}))]:[]);
      const rows=sessions.filter(c=>c.archived===!!onlyArchived[group]&&c.title.toLocaleLowerCase().includes(sessionNeedle));
      return <section key={group}><div className="group-row"><Button aria-label={name} title={group} aria-expanded={!collapsed[group]} onClick={()=>setCollapsed({...collapsed,[group]:!collapsed[group]})}><span aria-hidden="true">{collapsed[group]?'▸':'▾'}</span> {name}</Button>
      <Button aria-label={'显示选项 '+group} title={onlyArchived[group]?'仅已归档':'仅未归档'} aria-pressed={!!onlyArchived[group]} onClick={()=>setOnlyArchived({...onlyArchived,[group]:!onlyArchived[group]})}><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 6h18M6 12h12m-9 6h6"/></svg></Button>
      <Button aria-label={'移除工作区 '+group} title="移除工作区" onClick={()=>setRemovingGroup(group)}><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7"/></svg></Button><Button disabled={state.busy||!!fileSubmission} title="新会话" aria-label={'新会话 '+group} onClick={()=>{setCollapsed({...collapsed,[group]:false});setOnlyArchived({...onlyArchived,[group]:false});setSessionQuery('');newDraft(group)}}><PanelIcon name="chat"/></Button></div>
      {!collapsed[group]&&<div className="group-children">{rows.length===0&&<p>暂无{onlyArchived[group]?'已归档':'未归档'}会话</p>}{rows.map(c=><div className="child-row" key={c.task_id}>
      <Button disabled={state.busy||!!fileSubmission||c.archived} aria-label={c.title} aria-current={conversationOpen&&chat?.task_id===c.task_id||undefined} title={c.title} onClick={()=>{send({action:'select',workspace:group,task_id:c.task_id});navigate('chat')}}><span>{c.title}</span></Button>
      <Button aria-label={(onlyArchived[group]?'恢复 ':'归档 ')+c.title} onClick={()=>send({action:c.archived?'restore_session':'archive_session',workspace:group,task_id:c.task_id})}>{onlyArchived[group]?<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M4 4v6h6M4 10a8 8 0 1 1 2 9"/></svg>:<svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M3 7l9-4 9 4v11l-9 4-9-4zM3 7l9 4 9-4M12 11v11M7 5l9 4"/></svg>}</Button></div>)}</div>}</section>
    })}</div>
    {removingGroup&&<dialog aria-label="移除工作区" ref={el=>{if(el&&!el.open)el.showModal()}} onCancel={()=>setRemovingGroup('')}><p>确认移除「{removingGroup}」工作区？</p><div className="workspace-remove-actions"><Button onClick={()=>setRemovingGroup('')}>取消</Button><Button onClick={()=>{send({action:'remove_workspace',path:removingGroup});setRemovingGroup('')}}>确认移除</Button></div></dialog>}
    {archiveConfirmation&&<dialog aria-label="归档会话" ref={node=>{if(node&&!node.open)node.showModal();}} onCancel={()=>setArchiveConfirmation(null)}>
      <p>此会话正在运行或等待审核。</p><Button onClick={()=>setArchiveConfirmation(null)}>继续运行</Button>
      <Button onClick={()=>{send({action:'archive_session',...archiveConfirmation,stop:true});setArchiveConfirmation(null);}}>停止并归档</Button>
    </dialog>}
    <Button className="settings" aria-label="选项" title="选项" aria-haspopup="dialog" onClick={event=>openSettings(event.currentTarget)}>
      <PanelIcon name="settings"/><span className="nav-label">选项</span>
    </Button>
</aside><div className="workzone" data-workspace={tab}><main>{conversationOpen && <><ModuleHeading icon="chat" title={chat?.title||'新会话'}/><div className="tabs"><Button className={tab==='chat'?'active':''} onClick={()=>navigate('chat')}><span>对话</span></Button><Button className={tab==='todos'?'active':''} onClick={()=>navigate('todos')}><span>{todoLabel()}</span></Button><Button className={tab==='knowledge-history'?'active':''} onClick={()=>{setHistoryEntry(null);navigate('knowledge-history');}}><span>知识库变更</span></Button></div></>}{warning&&<dialog role="alertdialog" aria-label="警告" aria-describedby="desktop-warning-message"
  ref={node=>{if(node&&!node.open)node.showModal();}} onCancel={event=>{event.preventDefault();dismissWarning();}}>
  <h2>警告</h2><p id="desktop-warning-message">{warning.message}</p>
  <div className="modal-actions"><Button onClick={dismissWarning}>确认</Button>
    {warning.action&&<Button onClick={()=>{dismissWarning();warning.action?.run();}}>{warning.action.label}</Button>}
  </div>
</dialog>}
{state.migration_reviews?.map(review=><MigrationReviewCard key={review.id} review={review} decide={target=>send({action:'hpedia_migration_decide',review_id:review.id,target})}/>)}
{state.gui_term_confirmations?.filter(card=>detail!=='frontier'||!['frontier','progress'].includes(card.entity??'')).map(renderGuiConfirmation)}
{tab==='todos'?<ConversationTodos items={todos} key={chat?.task_id ?? ''}/>:tab==='test-cleanup'?<TestCleanupPanel send={send} pending={Boolean(state.gui_term_confirmations?.some(card=>card.entity==='test_cleanup'))}/>:tab==='bulletin'?<><BulletinBoard deleted={state.hpedia_deleted} links={state.bulletin_links||[]} terms={state.cards||[]}
  selected={boardLink} onOpen={link=>openCard(cardTarget(link.kind,link.id,link.owner))}/>
</>:tab==='knowledge-history'?<ConversationKnowledgeHistory entries={state.conversation_knowledge_history??[]}
  collections={state.pedias??[]} highlightedEntry={historyEntry}/>:tab==='hpedia'?<HpediaPanel key={pediaViewKey} workspacePedias={state.workspace_pedias} workspaceNames={state.workspace_names} pedias={state.pedias} pediaIdentity={state.pedia_identity} otherPediaEntries={state.other_pedia_entries} openOwnedEntry={(kind,id,owner)=>requestOwnedEntry(kind,id,owner,'hpedia')} scope={pediaScope} setScope={setPediaScope} requestCreation={requestPediaCreation} creation={pediaCreation} consumeCreation={()=>setPediaCreation(null)} deleted={state.hpedia_deleted} renderFrontiers={renderFrontiers} frontierRows={state.frontiers} questions={state.questions||[]} terms={state.cards||[]} send={send} closeDetail={closeDetail} cardEditor={{selected:cardView,viewEvent:cardViewEvent,commandError:cardError}}
  />:tab==='feishu'?<FeishuSetup send={send} close={()=>setTab('chat')}/>:tab==='retriever'?<RetrieverPanel send={send}/>:['knowledge','themes'].includes(tab)?<KnowledgeWorkbench key="knowledge" initialType={tab==='themes'?'theme':'all'} frontiers={state.frontiers||[]} cards={state.cards||[]} themes={state.themes||[]} materials={state.materials||[]} cardSelected={cardView} cardViewEvent={cardViewEvent} cardError={cardError} frontierSelected={frontierView} frontierViewEvent={frontierViewEvent} frontierError={frontierError} themeSelected={themeView} themeViewEvent={themeViewEvent} themeError={themeError}  onCommand={send}/>:tab==='materials'?null:tab==='schedules'?<SchedulePanel workspace={state.workspace} workspaces={state.workspaces} schedules={state.schedules||[]} onCommand={send}/>:<><div className="messages">
{!chat?.messages.length&&!state.busy?<ConversationHome key={JSON.stringify([state.workspace,chat?.task_id,suggestions.map(card=>card.key).sort()])} workspaceName={workspaceName} active={precision.active} transition={precision.transition} links={suggestions}/>:answerRows(chat?.messages || [],state.turns || []).map(({message:m,turn},i)=>{
  const linkedEntries = m.question_round_id ? (state.conversation_knowledge_history ?? []).filter(entry=>entry.round_ids.includes(m.question_round_id!)) : [];
  return <article key={i} className={m.role==='You'?'user':'assistant'}>{turn&&<TurnActivity key={turn.turn_id} events={state.trace||[]} turn={turn} retry={!state.busy && turn.turn_id===state.turns.at(-1)?.turn_id && ['failed','recovery_required'].includes(turn.status)?()=>send({action:'resume_turn',turn_id:turn.turn_id,operation_id:crypto.randomUUID()}):undefined} live={currentActivity?.turnId===turn.turn_id?currentActivity:null}/>}
  {m.question_round_id ? <div className="question-answer-message">{m.text}</div> : <Markdown components={{a:({href,children})=><a href={href} title={href} onClick={event=>{event.preventDefault();if(href==='#horizon-knowledge-history'){setHistoryEntry(null);navigate('knowledge-history');}else if(href?.startsWith('#horizon-file/'))send({action:'open_chat_file',id:href.slice(14)});else if(href?.startsWith('#horizon-card/'))openCard(href);else if(href)send({action:'open_source_url',url:href});}}>{children}</a>}}>{m.text || (turn?.status==='running' && live?.turnId===turn.turn_id ? live.text : '')}</Markdown>}
    {linkedEntries.map(entry=><Button key={knowledgeEntryKey(entry)}
      onClick={()=>{setHistoryEntry(knowledgeEntryKey(entry));navigate('knowledge-history');}}>查看已执行的知识库变更 · {entry.title}</Button>)}
    {!!m.pedia_updates?.length&&<AppliedPediaUpdates records={m.pedia_updates}/>}</article>})}{chat&&state.term_confirmations?.map(card=><TermConfirmationCard key={card.operation_id} card={card} terms={state.cards||[]} sources={state.archive_sources||[]}
  decide={choice=>send({action:card.entity==='test_cleanup'?'agent_cleanup_confirm':card.entity==='progress'?'agent_progress_confirm':'agent_archive_confirm',task_id:chat.task_id,operation_id:card.operation_id,choice})}/>)}<div ref={bottom}/></div><div className="compose-wrap">
  {draftFiles.length>0&&<div className="chat-files">{draftFiles.map(file=><div key={file.id}>
  {file.preview?<img src={file.preview} alt={file.name}/>:<span>{file.name}</span>}
  <button aria-label={'移除 '+file.name} disabled={!!fileSubmission} onClick={()=>removeFile(file)}>×</button></div>)}</div>}
  <RichComposer colors={colors} questionPanel={chat?.question_round && <ConversationQuestions
  key={chat.task_id + chat.question_round.id} round={chat.question_round} busy={state.busy}
  update={progress=>send({action:'question_draft',task_id:chat.task_id,progress})}
  submit={()=>send({action:'question_submit',task_id:chat.task_id,round_id:chat.question_round?.id,
    operation_id:crypto.randomUUID(),expected_version:chat.version})}/>}
    references={references} skills={skillRegistry?.registered} compact={chat && !state.busy && state.configured ? ()=>send({action:'compact',task_id:chat.task_id}):undefined} pending={!!fileSubmission||draftLoading} insertCard={insertCard} openCard={openCard} message={composerMessage} value={text} change={updateComposerText} submit={submit}><div className="compose-footer"><Button aria-label="添加附件" disabled={!!fileSubmission||draftLoading} onClick={chooseFiles}><svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 4v16M4 12h16"/></svg></Button><WorkspacePedias key={state.workspace} workspace={state.workspace} pedias={state.pedias||[]} activeIds={state.active_pedia_ids||[]} send={send}/><PrecisionSelect precision={precision.precision} onChange={precision.choose}/>{state.configured?<FixedSelect aria-label="选择模型" value={state.model} disabled={state.busy||state.configuring} onChange={e=>send({action:'select_model',model:e.target.value})}>{Array.from(new Set([state.model,...(state.models||[])])).filter(Boolean).map(m=><option key={m} value={m}>{m}</option>)}</FixedSelect>:<Button onClick={event=>openSettings(event.currentTarget)}>配置模型</Button>}{state.busy?<Button className="send" aria-label="停止" disabled={!chat||state.busy_task_id!==chat.task_id} onClick={()=>send({action:'stop',task_id:chat?.task_id})}>■</Button>:<Button className="send" aria-label="发送" disabled={(!text.trim()&&!draftFiles.length)||state.configuring||!!fileSubmission||draftLoading} onClick={submit}><svg aria-hidden="true" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 20V4m-7 7 7-7 7 7"/></svg></Button>}</div></RichComposer>{Boolean(state.unconnected_pedias?.length)&&<p role="status" className="hint">
    未连接的知识库：{state.unconnected_pedias?.map(item=>item.name).join('、')}
  </p>}<footer>{state.busy?'智能体正在运行':'就绪'} · Enter 发送 · Shift + Enter 换行</footer></div></>}
{tab==='materials'&&<LibraryPanel sources={state.archive_sources||[]} reports={state.archive_reports||[]}
  selectedVersion={selectedVersion} openVersion={row=>{closeDetail();setSelectedVersion(row);setDetail('report');}}
  selectedDocument={detail==='archive-document'?archiveDocument?.document.source_id:undefined}
  selectedReport={detail==='archive-report'?archiveReport?.report.report_id:undefined}
  openDocument={openArchiveSource} openReport={openArchiveReport}/>}
<MaterialsPanel selectedPackage={detail==='material'?selectedMaterial:null} onDismiss={dismissDetail} onCommand={send}/></main>
  {dialogEntry?.kind==='frontier'?<div key={dialogEntry.id}>{renderFrontiers(()=>false,0,undefined,true,undefined,state.frontiers?.find(item=>item.frontier_id===dialogEntry.id))}</div>:null}
  {dialogEntry&&dialogEntry.kind!=='frontier'?<HpediaPanel deleted={state.hpedia_deleted} key={dialogEntry.kind+dialogEntry.id} boardLink={dialogEntry} renderFrontiers={renderFrontiers} frontierRows={state.frontiers} questions={state.questions||[]} terms={state.cards||[]} send={send} closeDetail={closeDetail} cardEditor={{selected:cardView,viewEvent:cardViewEvent,commandError:cardError}}
  dismissBoard={dismissDetail}/>:null}
  {detail && ['report','archive-document','archive-report','source-url'].includes(detail) &&
    <MainPanelDialog key={editingArchiveDocument?'edit':'view'} title={editingArchiveDocument?'编辑资料':archiveDocument?.document.title ?? (detail==='archive-report' ? '资料详情' : undefined) ?? selectedVersion?.title ?? '原始来源链接'}
      beforeSave={editingArchiveDocument && archiveDocument && <Button type="button" variant="warning" onClick={()=>{
        send({action:'source_delete',operation_id:crypto.randomUUID(),source_id:archiveDocument.document.source_id,
          expected_version:archiveDocument.document.version});
        dismissDetail();
      }}>删除资料</Button>}
      closeLabel={editingArchiveDocument?'关闭':'关闭详情'}
      onCancel={dismissDetail}
      onSave={editingArchiveDocument && archiveDocument ? event=>{
        const values=new FormData(event.currentTarget);
        send({action:'source_update',operation_id:crypto.randomUUID(),source_id:archiveDocument.document.source_id,
          expected_version:archiveDocument.document.version,title:values.get('title'),summary:values.get('summary'),
          source_address:values.get('source_address')||null,judgment:values.get('judgment')});
        dismissDetail();
      }:undefined}>
      <div aria-label="资料详情">
        {detail==='report' && selectedVersion && <EditorReportView key={selectedVersion.report_id+':'+selectedVersion.version}
          entry={selectedVersion}/>}
        {detail==='archive-document' && archiveDocument && <>
          <label>标题<TextInput name="title" defaultValue={archiveDocument.document.title} required maxLength={500}/></label>
          <label>摘要<MultilineInput name="summary" defaultValue={archiveDocument.document.summary} required maxLength={2000}/></label>
          <SourceAddressField initial={archiveDocument.document.source_address??''}/>
          <label>状态<FixedSelect name="judgment" defaultValue={archiveDocument.document.judgment??'trusted'}>
            <option value="trusted">可信</option><option value="questionable">存疑</option><option value="retired">弃用</option>
          </FixedSelect></label>

          <ArchiveDocumentView key={archiveDocument.document.source_id} entry={{...archiveDocument,
            document:state.archive_sources?.find(source=>source.source_id===archiveDocument.document.source_id)??archiveDocument.document}} send={send}/>
        </>}
        {detail==='archive-report'&&archiveReport&&(state.archive_reports?.some(row=>row.report_id===archiveReport.report.report_id)===false
          ? <p role="status">报道已删除</p>
          : <ArchiveReportView entry={archiveReport} sources={state.archive_sources||[]} onOpenSource={openArchiveSource}
/>)}
        {detail==='source-url'&&sourceUrl&&<section aria-label="原始来源链接">
          <p>{sourceUrl}</p>
          <Button type="button" onClick={()=>send({action:'open_source_url',url:sourceUrl})}>在浏览器打开原文</Button>
        </section>}
      </div>
    </MainPanelDialog>}
  {detail==='owned-pedia' && ownedPediaLink && ownedPediaLink.kind!=='frontier' &&
    <MainPanelDialog title={ownedPediaLink.kind==='term'?'术语详情':'问答详情'} closeLabel="关闭详情" onCancel={dismissDetail}>
      <p>{state.pedias?.find(pedia=>pedia.identity===ownedPediaLink.owner)?.name}</p>
      {ownedPediaLink.kind==='term' ? <TermContents term={ownedPediaLink.entry}/> :
        <QuestionContents question={ownedPediaLink.entry} terms={ownedPediaLink.terms}
          openTerm={id=>requestOwnedEntry('term',id,ownedPediaLink.owner,tab==='hpedia'?'hpedia':'bulletin')} deleted={{}}/>}
    </MainPanelDialog>}
</div>{workspaceCopy&&<MainPanelDialog title="打开工作区副本" onCancel={()=>setWorkspaceCopy(null)}>
    <p>原工作区与副本同时存在。</p>
    <p>当前位置 {workspaceCopy.original}</p><p>所选位置 {workspaceCopy.copy}</p>
    <Button type="button" disabled={state.busy} onClick={()=>send({
      action:'workspace_copy_resolve',path:workspaceCopy.copy,decision:'switch',
    })}>切换到所选位置</Button>
    <Button type="button" variant="primary" disabled={state.busy} onClick={()=>send({
      action:'workspace_copy_resolve',path:workspaceCopy.copy,decision:'fork',
    })}>作为独立工作区打开</Button>
  </MainPanelDialog>}{librarySettings&&<MainPanelDialog title="资料库目录" onCancel={()=>setLibrarySettings(false)}>
  {libraryRows.map(([kind,label])=><form key={kind} onSubmit={event=>{
    event.preventDefault();setLibraryLocationError('');send({action:'switch_archive',path:libraryDirectories[kind]});
  }}>
    <label>{label}目录<input value={libraryDirectories[kind]||''}
      onChange={event=>{const path=event.target.value;setLibraryDirectories(current=>({...current,[kind]:path}));}} required /></label>
    <Button type="button" aria-label={`选择${label}目录`} onClick={()=>send({action:'choose_storage_directory',kind})}>选择目录</Button>
    <Button type="submit">切换{label}</Button>
  </form>)}
  {libraryLocationError&&<p role="alert">{libraryLocationError}</p>}
</MainPanelDialog>}
{creatingWorkspace&&<CreateWorkspaceDialog pedias={state.pedias??[]} send={send}
  onCancel={()=>setCreatingWorkspace(false)} onCreated={()=>{setCreatingWorkspace(false);navigate('chat');}}/>}{settings&&<ModelServices active={state.provider} appearance={appearance} providers={state.providers} services={state.model_services||[]}
    busy={state.busy||state.configuring} close={()=>setSettings(false)}/>}<StorageUpgradeDialog send={send}/></div>;
}
// A display move can change screen.width without resizing the content viewport.
let displayWidth = 0;
function updateFloatingWidth() {
  if (displayWidth !== window.screen.width) {
    displayWidth = window.screen.width;
    document.documentElement.style.setProperty('--display-quarter', displayWidth / 4 + 'px');
  }
}
updateFloatingWidth();
window.addEventListener('resize', updateFloatingWidth);
document.addEventListener('beforetoggle', updateFloatingWidth, true);
window.setInterval(updateFloatingWidth, 250);

createRoot(document.getElementById('root')!).render(<App/>);
