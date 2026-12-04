export function composerTrigger(value:string, caret:number) {
  if (caret < 0 || caret > value.length || /\S/u.test(value.charAt(caret))) return null;
  const match = /(?:^|\s)([/@])([^\s/@]*)$/u.exec(value.slice(0,caret));
  if (!match) {
    const word = /(?:^|\s)([^\s/@]+)$/u.exec(value.slice(0,caret));
    return word ? {marker:null,query:word[1],start:caret-word[1].length,end:caret} : null;
  }
  return {marker:match[1],query:match[2],start:caret-match[2].length-1,end:caret};
}

export function matchesQuery(label:string, query:string) {
  const candidate = label.toLowerCase();
  let offset = 0;
  for (const char of query.toLowerCase()) {
    const found = candidate.indexOf(char,offset);
    if (found < 0) return false;
    offset = found + 1;
  }
  return true;
}
