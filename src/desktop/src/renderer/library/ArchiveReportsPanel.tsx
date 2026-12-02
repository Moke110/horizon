import type {ArchiveSource} from './ArchiveSourcesPanel';
import {Collapsible} from '../common/elements/Collapsible';
import {Button} from '../common/elements/Button';
import React from 'react';
import {renderLocalHtml} from './LocalHtml';

export const assessmentDecisions: Record<string, string> = {
  completed: '已完成', questionable: '存疑', invalid: '失效',
};
export const reportJudgments:Record<string,string> = {completed:"可信",questionable:"存疑",invalid:"弃用"};
export const assessmentBases: Record<string, string> = {
  methodology: '重大研究方法错位', integrity: '诚信缺陷', interpretation: 'Agent 解读错误', correction: '误判更正',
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

export function ArchiveReportView({entry, assessment, onCorrect, sources, onOpenSource}: {
  sources: ArchiveSource[]; onOpenSource: (source: ArchiveSource) => void;
  entry: ArchiveReportOriginal; assessment?: ArchiveReport['assessment']; onCorrect?: () => void;
}) {
  const {report, html} = entry;
  return <section aria-label="报道条目">
    <h3>{report.title}</h3>
    <p>{report.summary}</p>
    {onCorrect && <Button type="button" onClick={onCorrect}>另起任务更正</Button>}
    <Collapsible title="条目信息"><dl style={{overflowWrap: 'anywhere'}}>
      <dt>Horizon ID</dt><dd>{report.horizon_id??report.report_id}</dd>
      {report.replaces_report_id && <><dt>取代的报道 ID</dt><dd>{report.replaces_report_id}</dd></>}
      <dt>类型</dt><dd>本地文件</dd>
      <dt>状态</dt><dd>{html===null?"文件丢失":reportJudgments[assessment?.decision??report.status]}</dd>
      {assessment && <>
        <dt>依据类别</dt><dd>{assessmentBases[assessment.basis]}</dd>
        <dt>重评理由</dt><dd>{assessment.reason}</dd>
        <dt>重评证据</dt><dd>{assessment.evidence}</dd>
      </>}
      <dt>SHA-256</dt><dd>{report.sha256}</dd>
      <dt>文件地址</dt><dd>{html===null?"NA":report.file_path}</dd>
    </dl></Collapsible>
    <h4>被报道文档</h4><ol>{report.covered_docs.map((identity, index) => {
      const source = sources.find(row => row.source_id === identity);
      return <li key={index}>{source ? <Button onClick={() => onOpenSource(source)}>{source.title}</Button> : identity}</li>;
    })}</ol>
    {html === null ? <p role="status">原文不可用</p>
      : <article aria-label="报道原文" className="local-html">{renderLocalHtml(html)}</article>}
  </section>;
}
