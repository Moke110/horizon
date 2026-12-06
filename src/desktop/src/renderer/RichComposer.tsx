import {knowledgeLabel} from './encyclopedia/knowledgeLabel';
import {cardLinks,cardTarget} from './cardReference';
import type {BulletinLink} from './encyclopedia/BulletinBoard';
import {useEffect, useLayoutEffect, useRef, useState, type ReactNode} from 'react';
import temml from 'temml';

import {composerTrigger, matchesQuery} from './composerTrigger';

type Link = {start:number; end:number; url:string};
export type ComposerReference={group:string;title:string;id:string;target:string};
type Props = {questionPanel?:ReactNode;children:ReactNode;chooseFile:(start:number,end:number)=>void;references:ComposerReference[];workspace?:string;skills?:{name:string;description:string}[];compact?:()=>void;pending:boolean;insertCard:React.RefObject<((target:string,markup:string)=>void)|null>;openCard:(target:string,restore:()=>void)=>void;value:string; change:(value:string)=>void; submit:()=>void; message:React.RefObject<(()=>string)|null>};

function source(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent || '';
  if (node instanceof HTMLElement && node.dataset.cardSource) return node.dataset.cardSource;
  if (node instanceof HTMLElement && node.hasAttribute('data-math')) return node.dataset.math!;
  if (node instanceof HTMLBRElement) return '\n';
  return Array.from(node.childNodes, source).join('');
}

function offset(root: HTMLElement, node: Node, index: number) {
  const range = document.createRange();
  range.setStart(root, 0);
  range.setEnd(node, index);
  return source(range.cloneContents()).length;
}

function position(root: HTMLElement, index: number): [Node, number] {
  for (const child of Array.from(root.childNodes)) {
    const length = source(child).length;
    if (index <= length) {
      if (child.nodeType === Node.TEXT_NODE) return [child,index];
      if (child instanceof HTMLElement && !child.hasAttribute('data-math') && !child.dataset.cardSource) return position(child,index);
      return [root,Array.from(root.childNodes).indexOf(child)+(index ? 1 : 0)];
    }
    index -= length;
  }
  return [root,root.childNodes.length];
}

function pastedLinks(text:string, start:number): Link[] {
  const links:Link[]=[];
  for (const match of text.matchAll(/https?:\/\/[^\s<>"'，。！？；、]+/gi)) {
    let url=match[0].replace(/[.,;:!？!）]+$/u,'');
    for(const [open,close] of [['(',')'],['[',']']]){
      let excess=url.split(close).length-url.split(open).length;
      while(excess>0 && url.endsWith(close)){url=url.slice(0,-1);excess--;}
    }
    try {
      const address=new URL(url);
      if (!address.username && !address.password) links.push({url,start:start+match.index!,end:start+match.index!+url.length});
    } catch { /* Incomplete URLs remain text. */ }
  }
  return links;
}

function markup(value:string,caret:number,links:Link[]) {
  const result=document.createDocumentFragment();
  type Run={start:number;end:number;node:HTMLElement};
  const runs:Run[]=[];
  for (const match of value.matchAll(/^( *)- /gm)) {
    const node=document.createElement('span');
    node.className='composer-bullet';
    node.textContent='-';
    const start=match.index!+match[1].length;
    runs.push({start,end:start+1,node});
  }
  for (const match of value.matchAll(/\[((?:\\.|[^\]\n])*)\]\(#horizon-file\/([a-f0-9-]+)\)/g)) {
    const node=document.createElement('a');
    node.href='#horizon-file/'+match[2]; node.dataset.cardSource=match[0]; node.dataset.fileId=match[2];
    node.textContent=match[1].replace(/\\(.)/g,'$1'); node.contentEditable='false';
    runs.push({start:match.index!,end:match.index!+match[0].length,node});
  }
  for (const match of value.matchAll(/\[((?:\\.|[^\]\n])*)\]\((#horizon-(?:local|library)\/[^()\s]+)\)/g)) {
    const node=document.createElement('span');
    node.dataset.cardSource=match[0]; node.textContent=match[1].replace(/\\(.)/g,'$1'); node.contentEditable='false';
    runs.push({start:match.index!,end:match.index!+match[0].length,node});
  }
  for (const match of value.matchAll(cardLinks)) {
    const node=document.createElement('a');
    node.href=cardTarget(match[2] as BulletinLink['kind'],match[3],match[4]);
    node.dataset.cardSource=match[0];
    node.textContent=match[1].replace(/\\(.)/g,'$1');
    node.contentEditable='false';
    runs.push({start:match.index!,end:match.index!+match[0].length,node});
  }
  for (const link of links) {
    const node=document.createElement('a');
    node.href=link.url; node.title=link.url; node.textContent=link.url;
    runs.push({...link,node});
  }
  const pattern=/(?<![^ \n])(?:(\*\*|\*|`|\$)([^\n]+?)\1|\\\[([^\n]+?)\\\])(?= )/g;
  for (const match of value.matchAll(pattern)) {
    const start=match.index!, end=start+match[0].length;
    if (caret>=start && caret<end) continue;
    const delimiter=match[1] || '\\[';
    const content=match[2] ?? match[3];
    const node=document.createElement('span');
    const hidden=(text:string) => {
      const marker=document.createElement('span'); marker.hidden=true; marker.textContent=text; node.append(marker);
    };
    hidden(delimiter);
    if (delimiter==='$' || delimiter==='\\[') {
      const formula=document.createElement('span');
      formula.dataset.math=content;
      temml.render(content,formula,{trust:false,throwOnError:false,maxExpand:300});
      node.append(formula);
    } else {
      const body=document.createElement(delimiter==='**'?'strong':delimiter==='*'?'em':'code');
      body.textContent=content; node.append(body);
    }
    hidden(delimiter==='\\['?'\\]':delimiter);
    runs.push({start,end,node});
  }
  let end=0;
  for (const run of runs.sort((a,b)=>a.start-b.start)) {
    if (run.start<end) continue;
    result.append(value.slice(end,run.start),run.node);
    end=run.end;
  }
  result.append(value.slice(end));
  return result;
}

export function RichComposer({value,change,submit,message,insertCard,openCard,pending,compact,skills=[],references,workspace,chooseFile,questionPanel,children}:Props) {
  const [trigger,setTrigger]=useState<ReturnType<typeof composerTrigger>>(null);
  const editor=useRef<HTMLDivElement>(null);
  const links=useRef<Link[]>([]);
  const current=useRef('');
  const caret=useRef(-1);
  const dismissed=useRef<{value:string;caret:number}|null>(null);
  const lastSelection=useRef([0,0]);
  const composing=useRef(false);
  useLayoutEffect(()=>{
    message.current=()=>{
      let result=current.current;
      for(const link of [...links.current].sort((a,b)=>b.start-a.start)){
        result=result.slice(0,link.start)+'<'+link.url+'>'+result.slice(link.end);
      }
      return result;
    };
    return ()=>{message.current=null;};
  },[message]);
  const redraw=(text:string,anchor:number,focus=anchor)=>{
    const root=editor.current!;
    root.replaceChildren(markup(text,focus,links.current));
    const suppress=dismissed.current?.value===text && dismissed.current.caret===focus;
    if (focus>=0 && !suppress) dismissed.current=null;
    setTrigger(anchor===focus && !suppress ? composerTrigger(text,focus) : null);
    caret.current=focus;
    if(focus>=0) lastSelection.current=[anchor,focus];
    if (focus>=0 && document.activeElement===root) {
      const [a,ai]=position(root,anchor),[f,fi]=position(root,focus);
      window.getSelection()?.setBaseAndExtent(a,ai,f,fi);
    }
  };
  const selection=()=>{
    const root=editor.current!,selection=window.getSelection();
    if (!selection?.anchorNode || !selection.focusNode || !root.contains(selection.anchorNode) || !root.contains(selection.focusNode)) return [current.current.length,current.current.length];
    return [offset(root,selection.anchorNode,selection.anchorOffset),offset(root,selection.focusNode,selection.focusOffset)];
  };
  const replace=(start:number,end:number,insert:string,paste=false)=>{
    const old=current.current;
    const next=old.slice(0,start)+insert+old.slice(end);
    const delta=insert.length-(end-start);
    links.current=links.current.flatMap(link=>link.end<=start?[link]:link.start>=end?[{...link,start:link.start+delta,end:link.end+delta}]:[]);
    if (paste) links.current.push(...pastedLinks(insert,start));
    current.current=next; redraw(next,start+insert.length); change(next);
  };
  useLayoutEffect(()=>{
    insertCard.current=(target,markup)=>{
      const root=editor.current!;
      const saved=document.activeElement===root?selection():lastSelection.current;
      root.focus();
      const existing=Array.from(root.querySelectorAll<HTMLElement>('[data-card-source]')).find(link=>link.getAttribute('href')===target||link.dataset.cardSource===markup);
      if(existing){
        const range=document.createRange(); range.selectNode(existing);
        const cursor=window.getSelection();cursor?.removeAllRanges();cursor?.addRange(range);
        return;
      }
      const limit=current.current.length;
      replace(Math.min(limit,...saved),Math.min(limit,Math.max(...saved)),markup);
    };
    return ()=>{insertCard.current=null;};
  });
  const input=()=>{
    if (composing.current) return;
    const element=editor.current!;
    // Chromium leaves a single caret placeholder after deleting the last character.
    const next=element.childNodes.length===1 && element.firstChild instanceof HTMLBRElement ? '' : source(element);
    const old=current.current;
    const [anchor,focus]=selection();
    let start=0,tail=0;
    while(start<Math.min(old.length,next.length) && old[start]===next[start]) start++;
    while(tail<Math.min(old.length,next.length)-start && old[old.length-1-tail]===next[next.length-1-tail]) tail++;
    replace(start,old.length-tail,next.slice(start,next.length-tail));
    redraw(next,anchor,focus);
  };
  useLayoutEffect(()=>{
    if (value!==current.current) {
      const old=current.current;
      let start=0,tail=0;
      while(start<Math.min(old.length,value.length)&&old[start]===value[start])start++;
      while(tail<Math.min(old.length,value.length)-start&&old[old.length-1-tail]===value[value.length-1-tail])tail++;
      const delta=value.length-old.length;
      links.current=links.current.flatMap(link=>link.end<=start?[link]:link.start>=old.length-tail?
        [{...link,start:link.start+delta,end:link.end+delta}]:[]);
      current.current=value; redraw(value,document.activeElement===editor.current?value.length:-1);
    }
  },[value]);
  useLayoutEffect(()=>{
    const update=()=>{
      if (composing.current || document.activeElement!==editor.current) return;
      const [anchor,focus]=selection();
      if(anchor!==focus) setTrigger(null);
      if (anchor===focus && focus!==caret.current) redraw(current.current,anchor,focus);
    };
    document.addEventListener('selectionchange',update);
    return ()=>document.removeEventListener('selectionchange',update);
  },[]);
  const query=trigger && trigger.marker!=='/'?trigger.query:null;
  const [localFiles,setLocalFiles]=useState<{query:string;workspace:string;files:ComposerReference[]}|null>(null);
  useEffect(()=>{
    setLocalFiles(null);
    if(query===null || !workspace)return;
    const id=crypto.randomUUID();
    const unsubscribe=window.horizon.subscribe(event=>{
      if(event.kind==='reference_files' && event.data.id===id){
        setLocalFiles({query,workspace,files:event.data.files.map((row:{title:string;target:string})=>({...row,group:'本地文件',id:row.title}))});
      }
    });
    const timer=setTimeout(()=>window.horizon.send({action:'reference_files',id,query}),120);
    return ()=>{clearTimeout(timer);unsubscribe();};
  },[query,workspace]);
  const matches=query===null?[]:[...references.filter(row=>matchesQuery(row.title,query)||matchesQuery(row.id,query)),...(localFiles && localFiles.query===query && localFiles.workspace===workspace?localFiles.files:[])];
  const [choiceIndex,setChoiceIndex]=useState<number|null>(null);
  useEffect(()=>setChoiceIndex(null),[query,trigger?.marker]);
  const referenceGroups=['knowledge','资料库','本地文件'];
  const visibleMatches=referenceGroups.flatMap(group=>matches.filter(row=>row.group===group).slice(0,40));
  const insertReference=(row:ComposerReference)=>{
    if(!trigger)return;
    editor.current?.focus();
    const label=row.title.replace(/[\\\[\]]/g,'\\$&');
    replace(trigger.start,trigger.end,'['+label+']('+row.target+')');
  };
  const commands = trigger?.marker==='/' ? [
    ...(compact ? [{name:'compact',description:'压缩会话'}] : []),
    ...skills,
  ].filter(({name,description})=>matchesQuery(name,trigger.query)||matchesQuery(description,trigger.query)) : [];
  const confirmCommand=(name:string)=>{
    if (!trigger) return;
    if (name==='compact') {
      replace(trigger.start,trigger.end,'');
      compact?.();
    } else {
      replace(trigger.start,trigger.end,'/'+name+' ');
    }
  };
  const explicitReference=trigger?.marker==='@';
  const activeChoice=choiceIndex??(explicitReference?0:-1);
  const showingReferences=explicitReference || visibleMatches.length>0;
  const completing=showingReferences || commands.length>0;
  const dismissCompletion=()=>{
    if (!trigger) return;
    dismissed.current={value:current.current,caret:trigger.end};
    setTrigger(null);
  };
  return <div onKeyDown={event=>{
    if (event.nativeEvent.isComposing || event.key!=='Escape' || !completing) return;
    event.preventDefault();
    event.stopPropagation();
    dismissCompletion();
    editor.current?.focus();
  }}>
    {(questionPanel || completing) && <div className="composer composer-panel">
      <div hidden={completing}>{questionPanel}</div>
      {showingReferences && <div className="composer-candidate reference-choices" role="group" aria-label="引用候选">
        {referenceGroups.map(group=><section key={group}><strong>{group==='knowledge'?knowledgeLabel():group}</strong>
          {matches.filter(row=>row.group===group).slice(0,40).map(row=><button key={row.target} aria-current={visibleMatches[activeChoice]?.target===row.target||undefined}
            onMouseDown={event=>event.preventDefault()} onClick={()=>insertReference(row)}>{row.title} · {row.id}</button>)}
        </section>)}
        <button onMouseDown={event=>event.preventDefault()} onClick={()=>{
          if (!trigger) return;
          dismissCompletion();
          chooseFile(trigger.start,trigger.end);
        }}>选择其他文件…</button>
      </div>}
      {commands.length>0 && <div className="composer-candidate" role="group" aria-label="指令候选">
        {commands.map(({name,description})=><button key={name} title={description} onMouseDown={event=>event.preventDefault()}
          onClick={()=>confirmCommand(name)}>/{name}</button>)}
      </div>}
    </div>}
    <div className="composer"><div ref={editor} role="textbox" aria-label="发送消息" aria-multiline="true" data-empty={!value}
    data-placeholder="发送消息，开始你的研究…" className="rich-composer" contentEditable={!pending} suppressContentEditableWarning
    onInput={input} onCompositionStart={()=>{composing.current=true;setTrigger(null);}} onCompositionEnd={()=>{composing.current=false;input();}}
    onBlur={event=>{if(!(event.relatedTarget instanceof Element && event.relatedTarget.closest('.composer-candidate')))redraw(current.current,-1);}}
    onMouseDown={event=>{if((event.target as HTMLElement).closest('a[data-card-source]'))event.preventDefault();}}
    onClick={event=>{
      const anchor=(event.target as HTMLElement).closest('a');
      if(anchor){
        event.preventDefault();
        if(anchor.dataset.fileId) window.horizon.send({action:'open_draft_file',id:anchor.dataset.fileId});
        else if(anchor.dataset.cardSource) {
          const saved=[...lastSelection.current];
          openCard(anchor.getAttribute('href')!,()=>{
            if(!editor.current)return;
            editor.current.focus();
            redraw(current.current,saved[0],saved[1]);
          });
        }
        else window.horizon.send({action:'open_source_url',url:anchor.href});
      }
    }}
    onPaste={event=>{
      event.preventDefault(); const [a,b]=selection();
      replace(Math.min(a,b),Math.max(a,b),event.clipboardData.getData('text/plain').replace(/\r\n?/g,'\n'),true);
    }}
    onDrop={event=>event.preventDefault()}
    onKeyDown={event=>{
      if (event.nativeEvent.isComposing) return;
      const [a,b]=selection(),start=Math.min(a,b),end=Math.max(a,b);
      if(event.key==='Backspace' && start===end) {
        const link=Array.from(current.current.matchAll(cardLinks)).find(match=>match.index!+match[0].length===start);
        if(link){event.preventDefault();replace(link.index!,start,'');return;}
      }
      const lineStart=current.current.lastIndexOf('\n',start-1)+1;
      const before=current.current.slice(lineStart,start);
      const list=/^( *)(\d+\.|-) (.*)$/.exec(before);
      if(showingReferences && visibleMatches.length && !event.shiftKey &&
         (event.key==='ArrowDown' || event.key==='ArrowUp' ||
          (event.key==='Enter' && activeChoice>=0))){
        event.preventDefault();
        const index=Math.min(activeChoice,visibleMatches.length-1);
        if(event.key==='Enter')insertReference(visibleMatches[index]);
        else {
          const next=event.key==='ArrowDown'?index+1:Math.max(0,index)-1;
          setChoiceIndex((next+visibleMatches.length)%visibleMatches.length);
        }
        return;
      }
      if(event.key==='Tab' && list) {
        event.preventDefault();
        if(event.shiftKey) {if(list[1].length) replace(lineStart,lineStart+Math.min(2,list[1].length),'');}
        else replace(lineStart,lineStart,'  ');
        redraw(current.current,Math.max(lineStart,start+(event.shiftKey?-Math.min(2,list[1].length):2)));
      }
      if(event.key==='Enter' && !event.shiftKey && commands.length && (commands[0].name==='compact' || trigger?.query!==commands[0].name)){
        event.preventDefault();confirmCommand(commands[0].name);return;
      }
      if(event.key==='Enter') {
        event.preventDefault();
        if(list) {
          if(!list[3].trim()) replace(lineStart,end,'');
          else replace(start,end,'\n'+list[1]+(list[2]==='-'?'-':(parseInt(list[2],10)+1)+'.')+' ');
        } else if(event.shiftKey) replace(start,end,'\n');
        else submit();
      }
    }}/>
    {children}</div>
  </div>;
}
