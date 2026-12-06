import {useId,useRef,type ReactNode} from 'react';
import {createPortal} from 'react-dom';
import {Button} from './Button';

export function HeaderMenu({label,children}:{label:string;children:ReactNode}) {
  const id=useId();
  const popup=useRef<HTMLDivElement>(null);
  return <><Button type="button" popoverTarget={id} className="header-menu-trigger" onClick={event=>{
    const box=event.currentTarget.getBoundingClientRect();
    if(popup.current){
      popup.current.style.top=(box.bottom+4)+'px';
      popup.current.style.right='min(' + Math.max(4,innerWidth-box.right) + 'px, calc(100vw - var(--floating-width)))';
    }
  }}>{label}</Button>{createPortal(<div id={id} ref={popup} popover="auto" className="header-action-popup"
    onClick={event=>{if((event.target as HTMLElement).closest('button'))popup.current?.hidePopover();}}>
    {children}</div>,document.body)}</>;
}
