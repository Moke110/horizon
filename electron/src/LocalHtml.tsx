import React, {type ReactNode} from 'react';

const contentTags=new Set([
  'article','section','header','footer','main','div','span','p','br','hr','h1','h2','h3','h4','h5','h6',
  'strong','b','em','i','u','small','s','sub','sup','code','pre','blockquote','ul','ol','li','dl','dt','dd',
  'table','thead','tbody','tfoot','tr','th','td','caption','figure','figcaption','img','details','summary','time',
]);
const inactiveTags=new Set(['script','style','template','noscript','iframe','object','embed','title']);

// Only emit concrete colors or references to the archive's own color variables.
function documentColor(value: string): string {
  const variable = /^var\(--([\w-]+)\)$/.exec(value);
  if (variable) return 'var(--archive-color-' + variable[1] + ')';
  return /^(?:#[0-9a-f]+|[a-z]+|(?:rgb|hsl)a?\([0-9.,% /+-]+\))$/i.test(value) &&
    CSS.supports('color', value) ? value : '';
}

function colorRule(rule: CSSStyleRule): string {
  const {selectorText, style} = rule;
  const declarations: string[] = [];
  if (selectorText === ':root') {
    for (const property of Array.from(style)) {
      if (!/^--[\w-]+$/.test(property)) continue;
      const color = documentColor(style.getPropertyValue(property).trim());
      if (color) declarations.push('--archive-color-' + property.slice(2) + ':' + color);
    }
  }
  const ink = documentColor(style.color);
  const fill = documentColor(style.backgroundColor || style.background);
  if (ink) declarations.push('color:' + ink);
  if (fill) declarations.push('background-color:' + fill);
  // Retain the thin solid rules used by Writer for colored dividers, tables and labels.
  for (const edge of ['border', 'border-top', 'border-right', 'border-bottom', 'border-left']) {
    const stroke = /^(\d+(?:\.\d+)?(?:pt|px)) solid (.+)$/i.exec(style.getPropertyValue(edge));
    if (!stroke || parseFloat(stroke[1]) > 8) continue;
    const color = documentColor(stroke[2]);
    if (color) declarations.push(edge + ':' + stroke[1] + ' solid ' + color);
  }
  if (!declarations.length) return '';

  const selectors = selectorText.split(',').map(part => part.trim())
    .filter(part => part.split(/\s*[>+~]\s*|\s+/).every(compound =>
      compound === ':root' || /^(?:[a-z][\w-]*|\.[\w-]+)(?:\.[\w-]+)*$/i.test(compound)))
    .map(part => part.replace(/^(?:html|body|:root)(?=[ >+~]|$)/, ':scope')
      .replace(/\.([\w-]+)/g, '[data-archive-classes~="$1"]'));
  return selectors.length ? selectors.join(',') + '{' + declarations.join(';') + '}' : '';
}

function colorRules(rules: CSSRuleList): string {
  const colors: string[] = [];
  for (const rule of Array.from(rules)) {
    if (rule instanceof CSSStyleRule) colors.push(colorRule(rule));
    if (rule instanceof CSSMediaRule && /^\(prefers-color-scheme: (?:dark|light)\)$/.test(rule.conditionText))
      colors.push('@media ' + rule.conditionText + '{' + colorRules(rule.cssRules) + '}');
  }
  return colors.filter(Boolean).join('\n');
}

// Parse offline, then scope the approved color declarations to this preview.
function reportColors(template: HTMLTemplateElement): string {
  const colors = Array.from(template.content.querySelectorAll('style'), style => {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(style.textContent ?? '');
    return colorRules(sheet.cssRules);
  }).filter(Boolean);
  return colors.length ? '@scope {' + colors.join('\n') + '}' : '';
}

function originalColors(node: Element): React.CSSProperties | undefined {
  if (!(node instanceof HTMLElement)) return;
  const {color, backgroundColor, fontStyle, fontWeight, textDecorationLine} = node.style;
  return {color, backgroundColor, fontStyle, fontWeight, textDecorationLine};
}

function renderNode(node:Node,key:number):ReactNode {
  if(node.nodeType===Node.TEXT_NODE)return node.textContent;
  if(!(node instanceof Element))return null;
  const tag=node.localName;
  if(inactiveTags.has(tag))return null;
  if(tag==='img'){
    const src=node.getAttribute('src')??'';
    return /^data:image\/(?:png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=]+$/i.test(src)
      ? <img key={key} src={src} alt={node.getAttribute('alt')??''}/>
      : node.getAttribute('alt');
  }
  const children=Array.from(node.childNodes,renderNode);
  if(tag==='hr'||tag==='br')return React.createElement(tag,{key});
  return contentTags.has(tag)
    ? React.createElement(tag,{key, 'data-archive-classes':node.getAttribute('class') ?? undefined, style:originalColors(node)},children)
    : <React.Fragment key={key}>{children}</React.Fragment>;
}

export function renderLocalHtml(html:string):ReactNode {
  // Template content stays inert. The preview only creates static elements with approved attributes.
  const template=document.createElement('template');
  template.innerHTML=html;
  const colors = reportColors(template);
  const children = Array.from(template.content.childNodes,renderNode);
  return colors ? <div><style>{colors}</style>{children}</div> : children;
}

// Build editable DOM from inert input using the same static element and image policy as the reader.
export function editableBody(html:string):DocumentFragment {
  const template=document.createElement('template');
  template.innerHTML=html;
  function copy(node:Node,parent:Node) {
    if(node.nodeType===Node.TEXT_NODE){parent.appendChild(document.createTextNode(node.textContent||''));return;}
    if(!(node instanceof Element)||inactiveTags.has(node.localName))return;
    let target=parent;
    if(contentTags.has(node.localName)){
      const element=document.createElement(node.localName);
      if(element instanceof HTMLImageElement){
        const src=node.getAttribute('src')||'';
        if(!/^data:image\/(?:png|jpe?g|gif|webp);base64,[A-Za-z0-9+/=]+$/i.test(src))return;
        element.src=src;element.alt=node.getAttribute('alt')||'';
      }
      const classes=node.getAttribute('class');
      if(classes)element.setAttribute('data-archive-classes',classes);
      Object.assign(element.style,originalColors(node));
      parent.appendChild(element);target=element;
    }
    for(const child of Array.from(node.childNodes))copy(child,target);
  }
  const fragment=document.createDocumentFragment();
  for(const child of Array.from(template.content.childNodes))copy(child,fragment);
  return fragment;
}

export function editedDocument(original:string,editor:HTMLElement):string {
  const template=document.createElement('template');
  template.innerHTML=original;
  const body=editor.cloneNode(true) as HTMLElement;
  for(const element of Array.from(body.querySelectorAll('[data-archive-classes]'))){
    element.className=element.getAttribute('data-archive-classes')!;
    element.removeAttribute('data-archive-classes');
  }
  return Array.from(template.content.querySelectorAll('style'),style=>style.outerHTML).join('')+body.innerHTML;
}
