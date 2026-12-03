import './configuration-panels.css';
import {Button} from '../common/elements/Button';
import {Checkbox} from '../common/elements/ChoiceElements';
import {ModuleHeading} from '../common/ModuleHeading';
import {Collapsible} from '../common/elements/Collapsible';
import React,{useEffect,useLayoutEffect,useRef,useState} from 'react';
import {TextInput} from '../common/elements/FormElements';

type Source = {
  id:string;
  name:string;
  description:string;
  configuration:'saved'|'environment'|'missing'|'public'|'optional';
  key_label:string|null;
  monthly_limit?:number|null;
  enabled:boolean;
  connected:boolean;
  connection:string;
};

function TavilyBudget({limit,disabled,send}:{
  limit:number|null|undefined;
  disabled:boolean;
  send:typeof window.horizon.send;
}) {
  return <form onSubmit={event=>{
    event.preventDefault();
    const fields=new FormData(event.currentTarget);
    const monthly_limit=Number(fields.get('monthly_limit'));
    if(fields.has('paygo_disabled')&&Number.isSafeInteger(monthly_limit)&&monthly_limit>0){
      send({action:'retriever_tavily_budget',paygo_disabled:true,monthly_limit});
    }
  }}>
    <h4>Tavily 免费预算</h4>
    <Checkbox name="paygo_disabled" defaultChecked={limit!=null} required disabled={disabled}>已在 Tavily 控制台关闭按量付费</Checkbox>
    <label>月度上限（credits）
      <TextInput name="monthly_limit" type="number" defaultValue={limit??''} min={1} max={Number.MAX_SAFE_INTEGER}
        step={1} required disabled={disabled}/>
    </label>
    <Button disabled={disabled}>保存免费预算</Button>
    {limit!=null&&<Button type="button" disabled={disabled}
      onClick={()=>send({action:'retriever_tavily_budget',paygo_disabled:false,monthly_limit:null})}>清除免费预算确认</Button>}
  </form>;
}

export function RetrieverPanel({send}:{send:typeof window.horizon.send}) {
  const [sources,setSources]=useState<Source[]>([]);
  const [error,setError]=useState('');
  const [testing,setTesting]=useState<string|null>(null);
  const panel=useRef<HTMLElement>(null);
  const scrollToTop=useRef(false);
  useLayoutEffect(()=>{
    if(scrollToTop.current){
      panel.current?.closest('main')?.scrollTo({top:0,behavior:'instant'});
      scrollToTop.current=false;
    }
  },[sources]);
  useEffect(()=>{
    const unsubscribe=window.horizon.subscribe(event=>{
      if(event.kind==='retriever_sources'){
        scrollToTop.current ||= event.data.added.length > 0;
        setSources(event.data.cards);
        if(event.data.completed_probe)setTesting(null);
        setError('');
      }
      if(event.kind==='retriever_error'){
        setTesting(null);
        setError(event.data);
      }
    });
    send({action:'retriever_sources'});
    return unsubscribe;
  },[send]);
  return <section className="configuration-panel" ref={panel} aria-label="信息源" aria-busy={!!testing}>
    <ModuleHeading title="信息源" icon="retriever">
    <Button type="button" disabled={!!testing} onClick={()=>{
      setTesting('all');
      send({action:'retriever_refresh'});
    }}>{testing==='all'?'正在刷新和测试…':'刷新并测试连接'}</Button></ModuleHeading>
    {error&&<p role="alert">{error}</p>}
    {!sources.length&&!error&&<p role="status">尚无信息源。</p>}
    {sources.map(source=><article key={source.id} className="card source-card"><div className="source-details">
      <h3>{source.name}</h3>
      <p>{source.description}</p>
      <div className="source-row">
      <Button type="button" disabled={!!testing} onClick={()=>{
        setTesting(source.id);
        send({action:'retriever_test',source:source.id});
      }}>{testing===source.id?'正在测试…':'测试连接'}</Button>
      <i aria-hidden="true" className={source.connected?'source-dot active':'source-dot'}/><span role="status">{source.connection||'尚未测试连接'}</span></div>
      {source.key_label?<Collapsible title={<><span>信息源配置</span> <i aria-hidden="true" className={source.configuration==='missing'?'source-dot':'source-dot active'}/> {{missing:'尚未配置 API Key',saved:'使用本机保存的配置',environment:'使用环境变量中的配置',public:'无需 API Key',optional:'可选 API Key，当前使用公开额度'}[source.configuration]}</>}>
      <form onSubmit={event=>{
        event.preventDefault();
        const form=event.currentTarget;
        const key=new FormData(form).get('key');
        send({action:'retriever_configure',source:source.id,key});
        form.reset();
      }}>
        <label>{source.key_label}<TextInput name="key" required type="password" maxLength={1024}
          autoComplete="off" disabled={!!testing}/></label>
        <Button disabled={!!testing}>保存配置</Button>
        {source.configuration==='saved'&&<Button type="button" disabled={!!testing}
          onClick={()=>send({action:'retriever_configure',source:source.id,key:null})}>移除本机配置</Button>}
      </form>
      {source.id==='tavily'&&source.configuration==='saved'&&
        <TavilyBudget key={source.monthly_limit??'unset'} limit={source.monthly_limit} disabled={!!testing} send={send}/>}
      </Collapsible>:<div className="source-row"><i aria-hidden="true" className="source-dot active"/>无需 API Key</div>}
      </div><div className="source-control"><button type="button" className="serious-switch" role="switch" aria-checked={source.enabled} aria-label={source.name+' 启用'} disabled={!!testing} onClick={()=>send({action:'retriever_toggle',source:source.id,enabled:!source.enabled})}><span aria-hidden="true" className="serious-pill"><span/></span><span>{source.enabled?'已启用':'已禁用'}</span></button></div>
    </article>)}
  </section>;
}
