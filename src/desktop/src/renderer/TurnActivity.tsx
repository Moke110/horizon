import type {TraceEvent} from './TracePanel';
export type ChatMessage = {role:string; text:string; turn_id?:string};
export type ConversationTurn = {turn_id:string; status:string; text?:string};
export type LiveActivity = {turnId:string; text:string; actions:{id:string; label:string; done:boolean}[]};

export function answerRows(messages:ChatMessage[], turns:ConversationTurn[]) {
  const rows:{message:ChatMessage; turn?:ConversationTurn}[] = [];
  let nextTurn = 0;
  for (let i = 0; i < messages.length; i++) {
    const message = messages[i];
    rows.push({message});
    if (message.role !== 'You') continue;
    // Older transcripts have no turn IDs. Match in turn order without consuming unrelated messages.
    const turn = message.turn_id ? turns.find(t => t.turn_id === message.turn_id) :
      turns[nextTurn]?.text === message.text ? turns[nextTurn] : undefined;
    if (!turn) continue;
    nextTurn = turns.indexOf(turn) + 1;
    const answer = messages[i+1];
    if (turn.status === 'completed' && answer?.role === 'Horizon' && (!answer.turn_id || answer.turn_id === turn.turn_id)) {
      rows.push({message:answer, turn});
      i++;
    } else {
      rows.push({message:{role:'Horizon',text:''}, turn});
    }
  }
  return rows;
}

function activityLabel(done:boolean, name?:string, isError?:boolean) {
  return (done?'完成':'调用')+' · '+name+(isError?' · 失败':'');
}

export function applyActivity(previous:LiveActivity|null, event:{turn_id:string;type:string;text?:string;toolCallId?:string;name?:string;isError?:boolean}):LiveActivity {
  const current = previous?.turnId === event.turn_id ? previous : {turnId:event.turn_id,text:'',actions:[]};
  if (event.type === 'text') return {...current,text:current.text+(event.text || '')};
  const done = event.type === 'tool_result';
  const id = event.toolCallId || event.name || '';
  const action = {id,label:activityLabel(done,event.name,event.isError),done};
  const index = current.actions.findIndex(item => item.id === id && (event.toolCallId || !item.done));
  const actions = [...current.actions];
  if (index >= 0 && (done || event.toolCallId)) actions[index] = action;
  else actions.push(action);
  return {...current,actions};
}

export function restoreActivity(turn:ConversationTurn|undefined, events:TraceEvent[], live:LiveActivity|null) {
  if (!turn || turn.status!=='running') return live;
  const actions = new Map<string,LiveActivity['actions'][number]>();
  for (const event of events) {
    if (event.turn_id!==turn.turn_id || !['tool_call','tool_result'].includes(event.type)) continue;
    const done = event.type==='tool_result';
    const id = (event.parent || '')+'/'+(event.toolCallId || event.sequence);
    actions.set(id,{id,done,label:activityLabel(done,event.name,event.isError)});
  }
  if (!actions.size) return live;
  return {turnId:turn.turn_id, text:live?.turnId===turn.turn_id?live.text:'', actions:[...actions.values()].slice(-3)};
}

export function TurnActivity({turn,live,openTrace}:{turn:ConversationTurn;live?:LiveActivity|null;openTrace:(turnId:string)=>void}) {
  const status = live?.text.trim() || turn.status === 'completed' ? '已完成' :
    ['paused','cancelled'].includes(turn.status) ? '已停止' : turn.status === 'running' ? '' : '运行失败';
  if (status) return <button type="button" className="turn-activity" data-turn-id={turn.turn_id} onClick={()=>openTrace(turn.turn_id)}>{status}</button>;
  return <div aria-live="polite">{live?.actions.slice(-3).map((action,i)=><div className="turn-activity" key={i}>{action.label}</div>)}</div>;
}
