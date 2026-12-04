import {useState} from 'react';
import {KnowledgeQuestionComparison,type KnowledgeComparison} from './KnowledgeQuestionComparison';

type Question = {text: string; kind: 'single' | 'multi' | 'text'; options?: string[]; comparison?:KnowledgeComparison; related_comparisons?:KnowledgeComparison[]};
type Answer = {selected?: number[]; custom?: string};
type Progress = {id: string; index: number; collapsed: boolean; answers: Answer[]};
export type QuestionRound = Progress & {questions: Question[]};

function answered(answer: Answer) {
  return Boolean((answer.selected?.length || answer.custom?.trim()) &&
    (!answer.custom || answer.custom.trim()));
}

export function ConversationQuestions({round, busy, update, submit}: {
  round: QuestionRound;
  busy: boolean;
  update: (progress: Progress) => void;
  submit: () => void;
}) {
  const [progress, setProgress] = useState<Progress>(() => ({
    id: round.id, index: round.index, collapsed: round.collapsed, answers: round.answers,
  }));
  const [customOpen, setCustomOpen] = useState<Record<number, boolean>>({});
  const {index, collapsed, answers} = progress;
  const question = round.questions[index];
  const answer = answers[index];
  const selected = answer.selected ?? [];
  const custom = answer.custom ?? '';
  const showCustom = question.kind === 'text' || (customOpen[index] ?? Boolean(custom));
  const change = (patch: Partial<Progress>) => {
    const next = {...progress, ...patch};
    setProgress(next);
    update(next);
  };
  const saveAnswer = (next: Answer) => change({
    answers: answers.map((value, i) => i === index ? next : value),
  });

  if (collapsed) return <button onClick={() => change({collapsed: false})}>继续回答问题</button>;

  return <section className="conversation-questions" aria-label="会话问题">
    <div className="compose-footer">
      <span>问题 {index + 1} / {round.questions.length}</span>
      <button onClick={() => change({collapsed: true})}>收起</button>
    </div>
    <fieldset>
      <legend>{question.text}</legend>
      {question.comparison && <KnowledgeQuestionComparison comparison={question.comparison}/>}
      {question.related_comparisons?.map((comparison, index) => <KnowledgeQuestionComparison key={index} comparison={comparison}/>)}
      {question.options?.map((option, i) => <label key={option}>
        <input type={question.kind === 'single' ? 'radio' : 'checkbox'}
          name={round.id} checked={selected.includes(i)} onChange={() => {
            if (question.kind === 'single') {
              setCustomOpen({...customOpen, [index]: false});
              saveAnswer({selected: [i]});
            } else {
              saveAnswer({...answer, selected: selected.includes(i) ? selected.filter(n => n !== i) : [...selected, i]});
            }
          }}/>
        {option}
      </label>)}
      {question.kind !== 'text' && <label>
        <input type={question.kind === 'single' ? 'radio' : 'checkbox'}
          name={round.id} checked={showCustom} onChange={() => {
            setCustomOpen({...customOpen, [index]: !showCustom});
            saveAnswer(question.kind === 'single' ? {} : {selected});
          }}/>
        自填
      </label>}
      {showCustom && <textarea aria-label="填写回答" value={custom}
        onChange={event => saveAnswer({...answer, custom: event.target.value})}/>}
    </fieldset>
    <div className="compose-footer">
      <button disabled={index === 0} onClick={() => change({index: index - 1})}>上一题</button>
      {index + 1 < round.questions.length
        ? <button disabled={!answered(answer)} onClick={() => change({index: index + 1})}>下一题</button>
        : <button disabled={busy || !answers.every(answered)} onClick={submit}>提交回答</button>}
    </div>
  </section>;
}
