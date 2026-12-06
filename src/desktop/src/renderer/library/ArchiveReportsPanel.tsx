import type {ArchiveSource} from './ArchiveSourcesPanel';
import {Button} from '../common/elements/Button';

export const assessmentDecisions: Record<string, string> = {
  completed: '已完成', questionable: '存疑', invalid: '失效',
};
export const reportJudgments:Record<string,string> = {completed:"可信",questionable:"存疑",invalid:"弃用"};
export const assessmentBases: Record<string, string> = {
  methodology: '重大研究方法错位', integrity: '诚信缺陷', interpretation: '智能体解读错误', correction: '误判更正',
};

export type ArchiveReport = {
  horizon_id?:string;
  report_id: string;
  title: string;
  summary: string;
  sha256: string;
  file_path: string | null;
  covered_docs: string[];
  status: 'completed';
  replaces_report_id?: string;
  assessment?: {decision: string; basis: string; reason: string; evidence: string};
};

export type ArchiveReportOriginal = {report: ArchiveReport; html: string | null};

export function ArchiveReportView({entry, sources, onOpenSource}: {
  sources: ArchiveSource[];
  onOpenSource: (source: ArchiveSource) => void;
  entry: ArchiveReportOriginal;
}) {
  const {report} = entry;
  return <section aria-label="报道条目">
    <h3>{report.title}</h3>
    <p>{report.summary}</p>
    <p>原文件：{entry.html === null ? '原文不可用' : report.file_path ?? '原文不可用'}</p>
    <h4>被报道文档</h4><ol>{report.covered_docs.map((identity, index) => {
      const source = sources.find(row => row.source_id === identity);
      return <li key={index}>{source ? <Button onClick={() => onOpenSource(source)}>{source.title}</Button> : identity}</li>;
    })}</ol>
  </section>;
}