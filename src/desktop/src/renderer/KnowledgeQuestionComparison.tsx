import {attributedSpans,type EditOrigin} from './knowledgeTextDiff';

type Snapshot = Record<string,unknown> | null;
export type KnowledgeComparison = {before:Snapshot; after:Snapshot};
export type KnowledgeStep = KnowledgeComparison & EditOrigin & {evidence?: {path:string; quote:string}};

const internalFields = new Set(['schema_version','operation_id','version','created_at','updated_at','resolved_at']);
const labels: Record<string, string> = {
  title:'标题', content:'内容', question:'问题', prompt:'题干', answer:'解答', description:'说明',
  aliases:'别名', sources:'来源', relations:'关联', validity:'有效性', tracked:'追踪',
  certainty:'确定性', status:'状态', term_ids:'引用术语',
};

function fieldText(value: unknown) {
  return typeof value === 'string' ? value : value === undefined ? '' : JSON.stringify(value, null, 2);
}

export function sourceLabel(origin: EditOrigin) {
  if (origin.source === 'other_session') return '其他会话 · ' + origin.source_title;
  if (origin.source === 'manual') return '手动或记录外修改';
  return '本会话';
}

export function sameKnowledgeContent(before:Snapshot, after:Snapshot) {
  return [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])]
    .filter(key => !internalFields.has(key))
    .every(key => fieldText(before?.[key]) === fieldText(after?.[key]));
}

export function KnowledgeQuestionComparison({comparison, steps}: {
  comparison:KnowledgeComparison; steps?:KnowledgeStep[];
}) {
  const {before, after} = comparison;
  const rows = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])]
    .filter(key => !internalFields.has(key))
    .map(key => ({key, runs:attributedSpans(fieldText(before?.[key]), fieldText(after?.[key]),
      steps?.map(step=>({after:fieldText(step.after?.[key]),origin:step})))}));
  return <div className="knowledge-question-comparison">
    {[before, after].map((card, side) => <section key={side} className="knowledge-question-card">
      <h4>{side ? '修改后' : '修改前'}</h4>
      {card ? <dl>{rows.filter(({key}) => key in card).map(({key,runs}) => <div key={key}>
        <dt>{labels[key] ?? key}</dt>
        <dd>{runs[side].map(({text,origin}, i) => origin
          ? <mark className={origin.source !== 'session' ? 'knowledge-text-neutral'
            : side ? 'knowledge-text-added' : 'knowledge-text-removed'} title={steps ? sourceLabel(origin) : undefined}
            key={i}>{text}</mark>
          : text)}</dd>
      </div>)}</dl> : <p>无此条目</p>}
    </section>)}
  </div>;
}
