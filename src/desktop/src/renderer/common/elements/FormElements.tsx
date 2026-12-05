import {Button} from './Button';
import React, {useEffect, useId, useLayoutEffect, useRef, useState} from 'react';
import {createPortal} from 'react-dom';

export function TextInput({className, ...props}: React.ComponentPropsWithRef<'input'>) {
  return <input {...props} className={['gui-text', className].filter(Boolean).join(' ')}/>;
}

export function MultilineInput({className, ...props}: React.ComponentPropsWithRef<'textarea'>) {
  return <textarea {...props} rows={1} className={['gui-text', 'gui-multiline', className].filter(Boolean).join(' ')}/>;
}

export function VariableList({label, items, onAdd, onEdit, onDelete, adding, editing, editor, onOutside, addDisabled}: {
  label: string;
  items: string[];
  onAdd: () => void;
  onEdit: (index: number) => void;
  onDelete: (index: number) => void;
  addDisabled?: boolean;
  adding?: boolean;
  editing?: number;
  editor?: React.ReactNode;
  onOutside?: () => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const id = useId();
  const editingInline = adding || editing !== undefined;
  useEffect(() => {
    if (!onOutside) return;
    const check = (event: PointerEvent | FocusEvent) => {
      if (event.target instanceof Node && !ref.current?.contains(event.target)) onOutside();
    };
    document.addEventListener('pointerdown', check);
    document.addEventListener('focusin', check);
    return () => {
      document.removeEventListener('pointerdown', check);
      document.removeEventListener('focusin', check);
    };
  }, [onOutside]);
  return <div className="gui-variable-list" ref={ref}>
    <Button type="button" className="gui-variable-toggle" aria-controls={id}
      aria-expanded={expanded} onClick={() => {
        if (expanded) onOutside?.();
        setExpanded(!expanded);
      }}>
      <span>{label}</span><span>{items.length ? `${items.length} 项` : '未添加'} <span aria-hidden="true" className="disclosure-indicator"/></span>
    </Button>
    <ul id={id} hidden={!expanded} aria-label={label}>
      {items.map((item, index) => <li key={index}>
        {editing === index ? editor : <>
          <span>{item}</span>
          <div className="gui-variable-actions">
            <Button type="button" aria-label={`编辑${label} ${item}`} disabled={editingInline} onClick={() => onEdit(index)}>编辑</Button>
            <Button type="button" aria-label={`删除${label} ${item}`} disabled={editingInline} onClick={() => onDelete(index)}>删除</Button>
          </div>
        </>}
      </li>)}
      {adding && <li>{editor}</li>}
      <li><Button type="button" aria-label={`新增${label}`} disabled={addDisabled || editingInline} onClick={onAdd}>+</Button></li>
    </ul>
  </div>;
}

export function MainPanelDialog({title, onCancel, onSave, saveDisabled, saveLabel = '保存修改', closeLabel = '关闭', children}: {
  title: string;
  onCancel: () => void;
  onSave?: React.FormEventHandler<HTMLFormElement>;
  saveDisabled?: boolean;
  saveLabel?: string;
  closeLabel?: string;
  children: React.ReactNode;
}) {
  const titleId = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const host = document.querySelector('main');
  useLayoutEffect(() => {
    const node = dialog.current;
    const opener = document.activeElement;
    const alignToPanel = () => node?.style.setProperty('--gui-dialog-left', (host?.getBoundingClientRect().left ?? 0) + 'px');
    const observer = new ResizeObserver(alignToPanel);
    if (host) observer.observe(host);
    alignToPanel();
    node?.showModal();
    return () => {
      observer.disconnect();
      node?.close();
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus();
    };
  }, [host]);

  if (!host) return null;
  return createPortal(<dialog className="gui-dialog-layer" aria-label={title} aria-labelledby={titleId} ref={dialog}
    onKeyDown={event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); onCancel(); } }}
    onCancel={event => { event.preventDefault(); onCancel(); }}
    onClick={event => { if (event.target === event.currentTarget) onCancel(); }}>
    <div className="gui-dialog">
      <div className="gui-dialog-heading">
        <h2 id={titleId}>{title}</h2>
        <Button type="button" aria-label={closeLabel} onClick={onCancel}>×</Button>
      </div>
      {onSave ? <form className="gui-dialog-form" onSubmit={event => {
        event.stopPropagation();
        event.preventDefault();
        onSave(event);
      }}>
        <div className="gui-dialog-content">{children}</div>
        <div className="gui-dialog-actions">
          <Button type="submit" variant="primary" disabled={saveDisabled}>{saveLabel}</Button>
        </div>
      </form> : <div className="gui-dialog-content">{children}</div>}
    </div>
  </dialog>, host);
}