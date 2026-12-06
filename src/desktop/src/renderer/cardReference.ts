import type {BoardKind, BulletinLink} from './encyclopedia/BulletinBoard';

export const cardLinks=/\[((?:\\.|[^\]\\\n])*)\]\(#horizon-card\/(term|question|frontier)\/([A-Za-z0-9_-]+)(?:\/([A-Za-z0-9_-]+))?\)/g;
export function cardTarget(kind:BoardKind,id:string,owner?:string) {return '#horizon-card/'+kind+'/'+id+(owner?'/'+owner:'');}
export function cardMarkup(card:BulletinLink) {
  const label=card.title.replace(/\s+/g,' ');
  return '['+label.replace(/[\\\[\]]/g,'\\$&')+']('+cardTarget(card.kind,card.id,card.owner)+')';
}
