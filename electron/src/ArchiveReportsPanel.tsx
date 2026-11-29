import type {ArchiveSource} from './ArchiveSourcesPanel';
import {Collapsible} from './gui/elements/Collapsible';
import {ModuleHeading} from './ModuleHeading';
import {Button} from './gui/elements/Button';
import React from 'react';
import {renderLocalHtml} from './LocalHtml';

export const assessmentDecisions: Record<string, string> = {
  completed: '已完成', questionable: '存疑', invalid: '失效',
};
export const assessmentBases: Record<string, string> = {
  methodology: '重大研究方法错位', integrity: '诚信缺陷', interpretation: 'Agent 解读错误', correction: '误判更正',
};

export type ArchiveReport = {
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

export function ArchiveReportsPanel({reports, onOpen}: {
  reports: ArchiveReport[];
  onOpen: (reportId: string) => void;
}) {
  return <section aria-label="资料库报道">
    <ModuleHeading title="报道" icon={null}/>
    {reports.length === 0 ? <p>尚无报道。</p> : <ul>{reports.map(report =>
      <li key={report.report_id}>
        <Button type="button" onClick={() => onOpen(report.report_id)}>{report.title} · 打开报道</Button>
        <span>{assessmentDecisions[report.assessment?.decision ?? report.status]}</span>
      </li>)}</ul>}
  </section>;
}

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
      <dt>报道 ID</dt><dd>{report.report_id}</dd>
      {report.replaces_report_id && <><dt>取代的报道 ID</dt><dd>{report.replaces_report_id}</dd></>}
      <dt>状态</dt><dd>{assessmentDecisions[assessment?.decision ?? report.status]}</dd>
      {assessment && <>
        <dt>依据类别</dt><dd>{assessmentBases[assessment.basis]}</dd>
        <dt>重评理由</dt><dd>{assessment.reason}</dd>
        <dt>重评证据</dt><dd>{assessment.evidence}</dd>
      </>}
      <dt>SHA-256</dt><dd>{report.sha256}</dd>
      {report.file_path && <><dt>文件地址</dt><dd>{report.file_path}</dd></>}
    </dl></Collapsible>
    <h4>被报道文档</h4><ol>{report.covered_docs.map((identity, index) => {
      const source = sources.find(row => row.source_id === identity);
      return <li key={index}>{source ? <Button onClick={() => onOpenSource(source)}>{source.title}</Button> : identity}</li>;
    })}</ol>
    {html === null ? <p role="status">原文不可用</p>
      : <article aria-label="报道原文" className="local-html">{renderLocalHtml(html)}</article>}
  </section>;
}
