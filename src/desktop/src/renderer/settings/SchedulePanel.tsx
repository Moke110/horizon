import {PrecisionSelect, type Precision} from '../SeriousMode';
import {FixedSelect} from '../common/elements/ChoiceElements';
import {Button} from '../common/elements/Button';
import {ModuleHeading} from '../common/ModuleHeading';
import {ConfigurationCard} from './ConfigurationCard';
import {MainPanelDialog, MultilineInput, TextInput} from '../common/elements/FormElements';
import React, {useEffect,useRef,useState} from 'react';

export type Schedule = {
  precision?: Precision; workspace?: string; schedule_id: string; version: number; title: string; scope: string; scope_kind?: string;
  interval_seconds: number; next_at: number; covered_until: number; last_trigger_at?: number;
  status: string; active_run?: {status: string} | null;
};

function localDateTime(seconds: number) {
  const date = new Date(seconds * 1000);
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0,19);
}

export function SchedulePanel({schedules, workspace, workspaces, onCommand}: {
  workspace?:string; workspaces?:string[]; schedules: Schedule[]; onCommand: (command:unknown) => void;
}) {
  const [formOpen,setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Schedule | null>(null);
  const [title, setTitle] = useState('');
  const [runWorkspace,setRunWorkspace]=useState('');
  const [scope, setScope] = useState('');
  const [precision,setPrecision] = useState<Precision>('serious');
  const [minutes, setMinutes] = useState(60);
  const [nextAt, setNextAt] = useState(() => localDateTime(Math.floor(Date.now()/1000) + 3600));
  const availableWorkspaces = [...new Set([...(workspaces||[]), ...(editing?.workspace?[editing.workspace]:[])])];

  const pending = useRef<string|null>(null);
  const [saving,setSaving] = useState(false);
  const [saveError,setSaveError] = useState('');
  const command = (value:object, operationId=crypto.randomUUID()) => onCommand({action:'schedule_command',operation_id:operationId,command:{
    schema_version:1, operation_id:operationId, ...value,
  }});
  useEffect(()=>window.horizon.subscribe(event=>{
    if(!pending.current || event.data?.operation_id!==pending.current)return;
    if(event.kind!=='schedule_saved' && event.kind!=='command_error')return;
    pending.current=null;
    setSaving(false);
    if(event.kind==='schedule_saved')closeForm();
    else setSaveError(event.data.message);
  }),[]);
  function closeForm() {
    if(pending.current)return;
    setFormOpen(false);
  }
  function edit(schedule:Schedule | null) {
    if(pending.current)return;
    setSaveError('');
    setFormOpen(true);
    setEditing(schedule);
    setTitle(schedule?.title ?? '');
    setScope(schedule?.scope ?? '');
    setRunWorkspace(schedule?.workspace || workspace || '');
    setPrecision(schedule?.precision ?? 'serious');
    setMinutes((schedule?.interval_seconds ?? 3600) / 60);
    setNextAt(localDateTime(schedule?.next_at ?? Math.floor(Date.now()/1000) + 3600));
  }

  return <section className="configuration-panel" aria-label="自动任务">
    <ModuleHeading title="自动任务" icon="schedules">
      <Button onClick={()=>edit(null)}>新建自动任务</Button>
    </ModuleHeading>
    {schedules.length===0 && <p>尚无自动任务。</p>}
    {schedules.map(schedule=>{
      const enabled = schedule.status !== 'paused';
      return <ConfigurationCard key={schedule.schedule_id} title={schedule.title} enabled={enabled} offLabel="已暂停"
        onToggle={()=>command({schedule_id:schedule.schedule_id,expected_version:schedule.version,action:enabled?'pause':'resume'})}>
        <p>{schedule.scope}</p>
        {schedule.workspace && <p>运行工作区 · {schedule.workspace}</p>}
        <p>精准度 · {{casual:'随意模式',serious:'认真模式',strict:'严格模式'}[schedule.precision ?? 'serious']}</p>
        <p>间隔 {schedule.interval_seconds/60} 分钟</p>
        <Button type="button" onClick={()=>edit(schedule)}>修改</Button>
      </ConfigurationCard>;
    })}
    {formOpen && <MainPanelDialog title={editing?'编辑自动任务':'新建自动任务'} onCancel={closeForm}
      saveDisabled={saving} onSave={()=>{
        if(pending.current)return;
        const operationId=crypto.randomUUID();
        pending.current=operationId;
        setSaveError('');
        setSaving(true);
        command({...editing ? {schedule_id:editing.schedule_id, expected_version:editing.version} : {scope_kind:'main_task'},
          title, scope, precision, workspace:runWorkspace, interval_seconds:Math.round(minutes * 60), next_at:Math.floor(new Date(nextAt).getTime()/1000)},operationId);
      }}>
      {saveError && <p role="alert">{saveError}</p>}
      <fieldset className="schedule-fields" disabled={saving}>
        <label>任务名称<TextInput autoFocus required maxLength={200} value={title} onChange={e=>setTitle(e.target.value)}/></label>
        <label>运行工作区<FixedSelect required value={runWorkspace} onChange={e=>setRunWorkspace(e.target.value)}>
          <option value="">请选择工作区</option>
          {availableWorkspaces.map(path=><option key={path} value={path}>{path}</option>)}
        </FixedSelect></label>
        <label>主智能体任务<MultilineInput required maxLength={16000} value={scope} onChange={e=>setScope(e.target.value)}/></label>
        <label>精准度<PrecisionSelect precision={precision} onChange={setPrecision}/></label>
        <label>下次执行（本地时间）<TextInput type="datetime-local" required step={1} value={nextAt} onChange={e=>setNextAt(e.target.value)}/></label>
        <label>执行间隔（分钟）<TextInput type="number" required min={1/60} step="any" value={minutes} onChange={e=>setMinutes(Number(e.target.value))}/></label>
      </fieldset>
    </MainPanelDialog>}
  </section>;
}
