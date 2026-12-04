export type EditOrigin = {source:'session' | 'other_session' | 'manual'; source_title?:string};
type Span = {text:string; origin?:EditOrigin};
type Token = {text:string; birth?:EditOrigin; baseline?:number};

const tokenize = (value: string): string[] => value.match(/\p{Script=Han}|[\p{L}\p{N}]+|\s+|./gu) ?? [];

function matches(left:string[], right:string[]) {
  const matched = new Map<number,number>();
  if (left.length * right.length <= 400_000) {
    const width = right.length + 1;
    const lengths = new Uint32Array((left.length + 1) * width);
    for (let i = left.length - 1; i >= 0; i--) {
      for (let j = right.length - 1; j >= 0; j--) {
        lengths[i * width + j] = left[i] === right[j]
          ? 1 + lengths[(i + 1) * width + j + 1]
          : Math.max(lengths[(i + 1) * width + j], lengths[i * width + j + 1]);
      }
    }
    for (let i = 0, j = 0; i < left.length && j < right.length;) {
      if (left[i] === right[j]) matched.set(j++, i++);
      else if (lengths[(i + 1) * width + j] >= lengths[i * width + j + 1]) i++;
      else j++;
    }
  } else {
    let start = 0, leftEnd = left.length - 1, rightEnd = right.length - 1;
    while (start <= leftEnd && start <= rightEnd && left[start] === right[start]) {
      matched.set(start, start);
      start++;
    }
    while (leftEnd >= start && rightEnd >= start && left[leftEnd] === right[rightEnd]) {
      matched.set(rightEnd--, leftEnd--);
    }
  }
  return matched;
}

function runs(tokens:string[], origins:(EditOrigin | undefined)[]):Span[] {
  const parts:Span[] = [];
  tokens.forEach((text, index) => {
    const tail = parts.at(-1);
    if (tail && tail.origin === origins[index]) tail.text += text;
    else parts.push({text,origin:origins[index]});
  });
  return parts;
}

export function attributedSpans(before:string, after:string, steps?:{after:string; origin:EditOrigin}[]) {
  const baseline = tokenize(before);
  let current:Token[] = baseline.map((text, index) => ({text,baseline:index}));
  const removed = new Map<number,EditOrigin>();
  for (const step of steps ?? [{after,origin:{source:'session' as const}}]) {
    const next = tokenize(step.after);
    const retained = matches(current.map(token=>token.text), next);
    const previousIndices = new Set(retained.values());
    current.forEach(({baseline}, index) => {
      if (baseline !== undefined && !previousIndices.has(index)) removed.set(baseline, step.origin);
    });
    current = next.map((text,index)=>{
      const from = retained.get(index);
      return from === undefined ? {text,birth:step.origin} : current[from];
    });
  }
  const final = current.map(token=>token.text);
  // A value restored later cancels its own prior edits in the net comparison.
  const netMatches = matches(baseline, final);
  const surviving = new Set(netMatches.values());
  return [
    runs(baseline, baseline.map((_,index)=>surviving.has(index) ? undefined : removed.get(index))),
    runs(final, current.map((token,index)=>netMatches.has(index) ? undefined : token.birth)),
  ];
}
