export type KnowledgeComparison = {
  before: Record<string, unknown> | null;
  after: Record<string, unknown> | null;
};

const internalFields = new Set(['schema_version','operation_id','created_at','updated_at','resolved_at']);
const labels: Record<string, string> = {
  title:'标题', content:'内容', question:'问题', prompt:'题干', answer:'解答', description:'说明',
  aliases:'别名', sources:'来源', relations:'关联', validity:'有效性', tracked:'追踪',
  certainty:'确定性', status:'状态', version:'版本', term_ids:'引用术语',
};

function fieldText(value: unknown) {
  return typeof value === 'string' ? value : value === undefined ? '' : JSON.stringify(value, null, 2);
}

function changedSpans(before: string, after: string) {
  const tokenize = (value: string) => value.match(/\p{Script=Han}|[\p{L}\p{N}]+|\s+|./gu) ?? [];
  const left = tokenize(before), right = tokenize(after);
  const removed = left.map(() => true), added = right.map(() => true);
  if (left.length * right.length <= 400_000) {
    const width = right.length + 1;
    const lengths = new Uint32Array((left.length + 1) * width);
    for (let i = left.length - 1; i >= 0; i--) {
      for (let j = right.length - 1; j >= 0; j--) {
        lengths[i * width + j] = left[i] === right[j]
          ? 1 + lengths[(i + 1) * width + j + 1]
          : Math.max(lengths[(i + 1) * width + j], lengths[i * width + j + 1]);
      }
    }
    for (let i = 0, j = 0; i < left.length && j < right.length;) {
      if (left[i] === right[j]) {
        removed[i++] = false;
        added[j++] = false;
      } else if (lengths[(i + 1) * width + j] >= lengths[i * width + j + 1]) i++;
      else j++;
    }
  } else {
    let start = 0, leftEnd = left.length - 1, rightEnd = right.length - 1;
    while (start <= leftEnd && start <= rightEnd && left[start] === right[start]) {
      removed[start] = added[start] = false;
      start++;
    }
    while (leftEnd >= start && rightEnd >= start && left[leftEnd] === right[rightEnd]) {
      removed[leftEnd--] = false;
      added[rightEnd--] = false;
    }
  }
  const runs = (tokens: string[], changed: boolean[]) => {
    const parts: {text: string; changed: boolean}[] = [];
    tokens.forEach((token, index) => {
      const tail = parts.at(-1);
      if (tail?.changed === changed[index]) tail.text += token;
      else parts.push({text: token, changed: changed[index]});
    });
    return parts;
  };
  return [runs(left, removed), runs(right, added)];
}

export function KnowledgeQuestionComparison({comparison}: {comparison: KnowledgeComparison}) {
  const {before, after} = comparison;
  const rows = [...new Set([...Object.keys(before ?? {}), ...Object.keys(after ?? {})])]
    .filter(key => !internalFields.has(key))
    .map(key => ({key, runs:changedSpans(fieldText(before?.[key]), fieldText(after?.[key]))}));
  return <div className="knowledge-question-comparison">
    {[before, after].map((card, side) => <section key={side} className="knowledge-question-card">
      <h4>{side ? '修改后' : '修改前'}</h4>
      {card ? <dl>{rows.filter(({key}) => key in card).map(({key,runs}) => <div key={key}>
        <dt>{labels[key] ?? key}</dt>
        <dd>{runs[side].map(({text,changed}, i) => changed
          ? <mark className={side ? 'knowledge-text-added' : 'knowledge-text-removed'} key={i}>{text}</mark>
          : text)}</dd>
      </div>)}</dl> : <p>无此条目</p>}
    </section>)}
  </div>;
}
