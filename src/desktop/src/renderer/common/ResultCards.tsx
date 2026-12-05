import {useLayoutEffect,useRef,type ReactNode,type RefObject} from 'react';
import {Button} from './elements/Button';

export function useMasonry(listRef:RefObject<HTMLUListElement|null>,enabled:boolean,content:unknown,sizeToContent=false) {
  useLayoutEffect(() => {
    const list = listRef.current;
    if (!enabled || !list) return;
    const items = Array.from(list.children) as HTMLLIElement[];
    const layout = () => {
      const style = getComputedStyle(list);
      const columns = Number(style.getPropertyValue('--term-columns'));
      const gap = parseFloat(style.columnGap);
      const inset = parseFloat(style.paddingInlineStart);
      const width = (list.clientWidth - inset - parseFloat(style.paddingInlineEnd) - (columns - 1) * gap) / columns;
      if (width <= 0) return;
      for (const item of items) item.style.width = width + 'px';
      const heights = items.map(item => item.getBoundingClientRect().height);
      const ends = Array(columns).fill(0);
      items.forEach((item,index) => {
        const column = ends.indexOf(Math.min(...ends));
        item.style.left = (inset + column * (width + gap)) + 'px';
        item.style.top = ends[column] + 'px';
        ends[column] += heights[index] + gap;
      });
      if (sizeToContent) list.style.height = Math.max(0,...ends) + "px";
    };
    layout();
    const observer = new ResizeObserver(layout);
    observer.observe(list);
    for (const item of items) observer.observe(item);
    return () => observer.disconnect();
  }, [listRef,enabled,content,sizeToContent]);
}

export function ResultCards({children,label,equalHeight=false,wide=false}:{children:ReactNode;label:string;equalHeight?:boolean;wide?:boolean}) {
  const ref=useRef<HTMLUListElement>(null);
  useMasonry(ref,!equalHeight,children,true);
  return <div className="module-card-container"><ul ref={ref} className={wide ? "module-card-list knowledge-wide-cards" : "module-card-list"} aria-label={label}>{children}</ul></div>;
}

export function ResultCard({title,summary,status,entry,selected,onOpen,action}:{title:ReactNode;summary:string;status?:string;entry?:{validity?:string;status?:string;tracked:boolean};selected:boolean;onOpen:()=>void;action?:ReactNode}) {
  const stateLabel=entry?.validity ? (entry.validity==='valid'?'有效':'存疑') : entry?.status;
  const description=entry && [
    stateLabel && ('状态：'+stateLabel),
    '追踪中：'+(entry.tracked?'是':'否')
  ].filter(Boolean).join('，');
  return <li><Button type="button" title={description} aria-description={description} data-tracked={entry?.tracked} data-result aria-current={selected||undefined} onClick={onOpen}>
    <span className="entry-heading"><span className="workbench-result-title">{title}</span></span>
    {entry && <span className="entry-states">
      {stateLabel && <span className="entry-validity">{stateLabel}</span>}
      {entry.tracked && <span className="entry-tracking"><svg aria-hidden="true" width="14" height="16" viewBox="0 0 14 16" fill="currentColor"><path d="M2 1h10v14l-5-3-5 3z"/></svg>追踪中</span>}
    </span>}
    {summary&&<span className="module-card-summary">{summary}</span>}
    {status&&<span className="workbench-result-meta"><span>{status}</span></span>}
  </Button>{action}</li>;
}
