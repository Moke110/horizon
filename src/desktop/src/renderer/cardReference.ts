import type {BoardKind, BulletinLink} from './encyclopedia/BulletinBoard';

export const cardLinks=/\[((?:\\.|[^\]\\\n])*)\]\(#horizon-card\/(term|question|frontier)\/([A-Za-z0-9_-]+)(?:\/([A-Za-z0-9_-]+))?\)/g;
export function cardTarget(kind:BoardKind,id:string,owner?:string) {return '#horizon-card/'+kind+'/'+id+(owner?'/'+owner:'');}
export function cardMarkup(card:BulletinLink) {
  const label=card.title.replace(/\s+/g,' ');
  return '['+label.replace(/[\\\[\]]/g,'\\$&')+']('+cardTarget(card.kind,card.id,card.owner)+')';
}

export type DraftColors=Record<string,number|null>;

// Reserve surviving destinations first so insertion order cannot steal their colors.
export function draftColors(text:string,previous:DraftColors={}):DraftColors {
  const keys=new Set(Array.from(text.matchAll(cardLinks),match=>match[2]+'/'+match[3]));
  const assigned:DraftColors={};
  const available=new Set(Array.from({length:100},(_,index)=>index));
  for(const key of keys){
    const slot=previous[key];
    if(slot===null || available.delete(slot))assigned[key]=slot;
  }
  const pool=[...available];
  for(const key of keys){
    if(key in assigned)continue;
    const index=Math.floor(Math.random()*pool.length);
    assigned[key]=pool.length?pool.splice(index,1)[0]:null;
  }
  return assigned;
}
