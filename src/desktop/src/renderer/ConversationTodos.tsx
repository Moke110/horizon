import {knowledgeLabel} from './encyclopedia/knowledgeLabel';

export type Todo = {
  id?:string; text:string; status:'pending'|'active'|'done'|'in-progress'|'completed'|'failed'|'removed';
  review_id?:string; acceptance?:string; executor?:string; dependencies?:string[]; evidence?:string;
  acceptanceCheck?:{executor:string; childId?:string; error?:string};
  attempts?:number; goal?:true; taskId?:string; changes?:string[];
};

export const todoLabel = () => knowledgeLabel() === 'Knowledge' ? 'To-do List' : '待办清单';
const statusLabels = {
  en: {pending:'Pending',active:'In progress',done:'Completed','in-progress':'In progress',completed:'Completed',failed:'Failed',removed:'Removed'},
  zh: {pending:'待处理',active:'进行中',done:'已完成','in-progress':'进行中',completed:'已完成',failed:'失败',removed:'已弃用'},
};

export function ConversationTodos({items, session, expanded, setExpanded}: {
  items: Todo[]; session: string; expanded: Record<string, boolean>;
  setExpanded: (key: string, value: boolean) => void;
}) {
  const en = todoLabel() === 'To-do List';
  const labels = statusLabels[en ? 'en' : 'zh'];

  const renderItem = (item: Todo, index: number, children: Todo[] = []) => {
    const key = JSON.stringify([session, item.id ?? item.review_id ?? index]);
    const open = expanded[key] ?? ['pending','active','in-progress'].includes(item.status);
    return <li key={key}>
      <details open={open}>
        <summary onClick={event => { event.preventDefault(); setExpanded(key, !open); }}>
          {item.goal && (en ? 'Goal · ' : '目标 · ')}
          {item.taskId && (en ? 'Sub-task · ' : '子任务 · ')}
          {labels[item.status]} · {item.text}
        </summary>
        {item.executor && <div>{en ? 'Executor' : '执行者'} · {item.executor}</div>}
        {item.acceptance && <div>{en ? 'Acceptance criteria' : '验收条件'} · {item.acceptance}</div>}
        {item.dependencies?.map(id => {
          const prerequisite = items.find(other => other.id === id);
          const met = prerequisite?.status === 'done' || prerequisite?.status === 'completed';
          return <div key={id}>{en ? (met ? 'Dependency met' : 'Waiting for dependency') : (met ? '已满足依赖' : '等待前置任务')} · {prerequisite?.text ?? id}</div>;
        })}
        {item.changes?.map((reason, i) => <div key={i}>{en ? 'Change reason' : '变更原因'} · {reason}</div>)}
        {item.acceptanceCheck && <div>{en ? 'Acceptance Executor' : '验收执行者'} · {item.acceptanceCheck.executor}</div>}
        {item.acceptanceCheck?.error && <div>{item.acceptanceCheck.error}</div>}
        {item.evidence && <div>{en ? 'Acceptance evidence' : '验收记录'} · {item.evidence}</div>}
        {children.length > 0 && <ol>{children.map((child, i) => renderItem(child, i))}</ol>}
      </details>
    </li>;
  };

  return <section className={items.length ? undefined : "conversation-empty"} aria-label={todoLabel()}>{items.length
    ? <ol>{items.filter(item => !item.taskId).map((item, i) => renderItem(item, i,
      item.goal ? items.filter(other => other.taskId === item.id) : []))}</ol>
    : <p>{en ? 'No to-do items' : '暂无待办事项'}</p>}</section>;
}
