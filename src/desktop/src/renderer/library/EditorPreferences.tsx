import React from 'react';
import {Collapsible} from '../common/elements/Collapsible';
export type FrontierChoice = {frontier_id:string; question:string; status:string};
type StyleKey = 'length'|'structure';
export type WritingPreference = {id:string; version:number; key:StyleKey; value:string;
  scope?:string; frontier_id?:string|null};

const labels:Record<StyleKey,Record<string,string>> = {
  length:{standard:'标准', concise:'简洁', detailed:'详细'},
  structure:{standard:'标准', sections:'分节', conclusion_first:'结论前置'},
};
const names:Record<StyleKey,string> = {length:'篇幅', structure:'结构'};
const scopeLabels:Record<string,string> = {default:'默认', global:'全局', frontier:'Frontier', once:'本次'};

export function UsedWritingPreferences({rows, frontiers}: {rows:WritingPreference[]; frontiers:FrontierChoice[]}) {
  const preferences = rows.filter(row=>row.key);
  if (!preferences.length) return null;
  return <Collapsible title="本版使用的写作偏好"><ul>{preferences.map(row=>
    <li key={row.key}>{names[row.key]} · {labels[row.key][row.value]} · {scopeLabels[row.scope || 'default']}{row.frontier_id && ` · ${frontiers.find(item=>item.frontier_id===row.frontier_id)?.question || row.frontier_id}`} · v{row.version}</li>)}</ul></Collapsible>;
}
