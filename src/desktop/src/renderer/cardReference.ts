import type {BoardKind, BulletinLink} from './encyclopedia/BulletinBoard';

const names={term:'术语',question:'问题',frontier:'前沿'};
export const cardLinks=/\[((?:\\.|[^\]\\\n])*)\]\(#horizon-card\/(term|question|frontier)\/([A-Za-z0-9_-]+)(?:\/([A-Za-z0-9_-]+))?\)/g;
export function cardTarget(kind:BoardKind,id:string,owner?:string) {return '#horizon-card/'+kind+'/'+id+(owner?'/'+owner:'');}
export function cardMarkup(card:BulletinLink) {
  const label='['+names[card.kind]+']'+card.title.replace(/\s+/g,' ');
  return '['+label.replace(/[\\\[\]]/g,'\\$&')+']('+cardTarget(card.kind,card.id,card.owner)+')';
}
