import type {ReactNode} from 'react';

import {PanelIcon, type PanelName} from './PanelIcon';

export function ModuleHeading({icon,title,children}:{icon:PanelName;title:string;children?:ReactNode}) {
  return <header className="dictionary-heading"><h1><span aria-hidden="true"><PanelIcon name={icon}/></span><span className="module-title" title={title}>{title}</span></h1>{children}</header>;
}
