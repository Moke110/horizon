import React, {type ReactNode} from 'react';

const contentTags=new Set([
  'article','section','header','footer','main','div','span','p','br','hr','h1','h2','h3','h4','h5','h6',
  'strong','b','em','i','u','small','s','sub','sup','code','pre','blockquote','ul','ol','li','dl','dt','dd',
  'table','thead','tbody','tfoot','tr','th','td','caption','figure','figcaption','img','details','summary','time',
]);
const inactiveTags=new Set(['script','style','template','noscript','iframe','object','embed','title']);

// The archive may supply its own color definitions. Never attach its stylesheet to the document.
function reportColors(template: HTMLTemplateElement): string {
  const rules: CSSStyleRule[] = [];
  for (const style of Array.from(template.content.querySelectorAll('style'))) {
    const sheet = new CSSStyleSheet();
    sheet.replaceSync(style.textContent ?? '');
    for (const rule of Array.from(sheet.cssRules)) if (rule instanceof CSSStyleRule) rules.push(rule);
  }

  const variables = new Map<string, string>();
  for (const {selectorText, style} of rules) {
    if (selectorText !== ':root') continue;
    for (const property of Array.from(style)) {
      if (property.startsWith('--')) variables.set(property, style.getPropertyValue(property).trim());
    }
  }
  function literal(value: string) {
    const variable = /^var\((--[\w-]+)\)$/.exec(value);
    const color = variable ? variables.get(variable[1]) ?? '' : value;
    // Allow literal colors, including the numeric forms returned by the CSS parser.
    return /^(?:#[0-9a-f]+|[a-z]+|(?:rgb|hsl)a?\([0-9.,% /+-]+\))$/i.test(color) &&
      CSS.supports('color', color) ? color : '';
  }

  const colors: string[] = [];
  for (const {selectorText, style} of rules) {
    const ink = literal(style.color);
    const fill = literal(style.backgroundColor || style.background);
    if (!ink && !fill) continue;
    for (const part of selectorText.split(',')) {
      const selector = part.trim();
      // Writer uses tag, class and descendant selectors. Keep source classes outside the app namespace.
      if (!/^(?:[a-z][\w-]*|\.[\w-]+)(?:[ .][\w-]+)*$/i.test(selector) && selector !== ':root') continue;
      const scoped = selector.replace(/^(?:html|body|:root)(?= |$)/, ':scope')
        .replace(/\.([\w-]+)/g, '[data-archive-classes~="$1"]');
      colors.push(scoped + '{' + (ink ? 'color:' + ink + ';' : '') +
        (fill ? 'background-color:' + fill + ';' : '') + '}');
    }
  }
  return colors.length ? '@scope {' + colors.join('\n') + '}' : '';
}

function originalColors(node: Element): React.CSSProperties | undefined {
  if (!(node instanceof HTMLElement)) return;
  const {color, backgroundColor} = node.style;
  if (color || backgroundColor) return {color, backgroundColor};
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
