import {Button} from '../common/elements/Button';
import {ModuleHeading} from '../common/ModuleHeading';
import {Collapsible} from '../common/elements/Collapsible';
import {TextInput} from '../common/elements/FormElements';
import React, {useEffect,useRef,useState} from 'react';

export type Schedule = {
  schedule_id: string; version: number; title: string; scope: string; scope_kind?: string;
  interval_seconds: number; next_at: number; covered_until: number; last_trigger_at?: number;
  status: string; active_run?: {status: string} | null;
};

function localDateTime(seconds: number) {
  const date = new Date(seconds * 1000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,19);
}

export function SchedulePanel({schedules, limits, onCommand}: {
  schedules: Schedule[]; limits: {main:number; children:number}; onCommand: (command:unknown) => void;
}) {
  const [formOpen,setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Schedule | null>(null);
  const [title, setTitle] = useState('');
  const [scope, setScope] = useState('');
  const [minutes, setMinutes] = useState(60);
  const [nextAt, setNextAt] = useState(() => localDateTime(Math.floor(Date.now()/1000) + 3600));
  const [main, setMain] = useState(limits.main);
  const [children, setChildren] = useState(limits.children);

  const pending = useRef<string|null>(null);
  const [saving,setSaving] = useState(false);
  const command = (value:object, operationId=crypto.randomUUID()) => onCommand({action:'schedule_command',operation_id:operationId,command:{
    schema_version:1, operation_id:operationId, ...value,
  }});
  useEffect(()=>window.horizon.subscribe(event=>{
    if(!pending.current || event.data?.operation_id!==pending.current)return;
    if(event.kind!=='schedule_saved' && event.kind!=='command_error')return;
    pending.current=null;
    setSaving(false);
    if(event.kind==='schedule_saved')closeForm();
  }),[]);
  const launcher=useRef<HTMLButtonElement|null>(null);
  function closeForm() {
    if(pending.current)return;
    setFormOpen(false);
    launcher.current?.focus();
  }
  function edit(schedule:Schedule | null, button:HTMLButtonElement) {
    if(pending.current)return;
    launcher.current=button;
    setFormOpen(true);
    setEditing(schedule);
    setTitle(schedule?.title ?? '');
    setScope(schedule?.scope ?? '');
    setMinutes((schedule?.interval_seconds ?? 3600) / 60);
    setNextAt(localDateTime(schedule?.next_at ?? Math.floor(Date.now()/1000) + 3600));
  }

  return <div className="trace configuration-panel"><ModuleHeading title="自动任务" icon="◷">
    <Button onClick={e=>edit(null,e.currentTarget)}>新建计划</Button></ModuleHeading>
    {schedules.length===0 && <p>尚无计划。</p>}
    {schedules.map(s=><section className="child-result" key={s.schedule_id}>
      <h3>{s.title}</h3><p>{s.scope}</p>
      <p>{s.status === 'paused' ? '已暂停' : '已启用'} · 间隔 {s.interval_seconds/60} 分钟</p>
      <p>下次执行 {new Date(s.next_at*1000).toLocaleString()}</p>
      {s.scope_kind !== 'main_task' && <p>已覆盖至 {new Date(s.covered_until*1000).toLocaleString()}</p>}
      {s.last_trigger_at !== undefined && <p>上次触发 {new Date(s.last_trigger_at*1000).toLocaleString()}</p>}
      {s.active_run?.status==='coverage_pending' && <><p>缺少有效的执行覆盖声明，范围未推进。</p>
        <Button onClick={()=>command({schedule_id:s.schedule_id,expected_version:s.version,action:'abandon_run'})}>放弃待复核执行</Button></>}
      <Button onClick={e=>edit(s,e.currentTarget)}>修改</Button>
      <Button onClick={()=>command({schedule_id:s.schedule_id,expected_version:s.version,action:s.status==='paused'?'resume':'pause'})}>{s.status==='paused'?'恢复计划':'暂停计划'}</Button>
    </section>)}
    {formOpen && <form key={editing?.schedule_id??"create"} aria-label="计划配置" onKeyDown={e=>{if(e.key==="Escape"){e.preventDefault();closeForm();}}} onSubmit={event => {
      event.preventDefault();
      if(pending.current)return;
      const operationId=crypto.randomUUID();
      pending.current=operationId;
      setSaving(true);
      command({...editing ? {schedule_id:editing.schedule_id, expected_version:editing.version} : {scope_kind:'main_task'},
        title, scope, interval_seconds:Math.round(minutes * 60), next_at:Math.floor(new Date(nextAt).getTime()/1000)},operationId);
    }}>
      <fieldset disabled={saving}><label>计划名称<TextInput autoFocus required maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label>
      <label>主代理任务<TextInput required maxLength={16000} value={scope} onChange={e=>setScope(e.target.value)}/></label>
      <label>下次执行（本地时间）<TextInput type="datetime-local" required step={1} value={nextAt} onChange={e=>setNextAt(e.target.value)}/></label>
      <label>执行间隔（分钟）<TextInput type="number" required min={1/60} step="any" value={minutes} onChange={e=>setMinutes(Number(e.target.value))}/></label>
      <Button type="submit">{editing?'保存修改':'创建计划'}</Button>
      <Button type="button" onClick={closeForm}>取消修改</Button></fieldset>
    </form>}
    <Collapsible title="执行上限">
    <form onSubmit={e=>{e.preventDefault();onCommand({action:'schedule_limits',main,children});}}>
      <label>主任务<TextInput type="number" required min={1} max={32} step={1} value={main} onChange={e=>setMain(Number(e.target.value))}/></label>
      <label>子代理<TextInput type="number" required min={1} max={32} step={1} value={children} onChange={e=>setChildren(Number(e.target.value))}/></label>
      <Button>保存上限</Button>
    </form></Collapsible>
  </div>;
}
