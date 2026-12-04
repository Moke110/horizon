import assert from 'node:assert/strict';
import test from 'node:test';
import {attributedSpans} from '../../src/desktop/src/renderer/knowledgeTextDiff.ts';

test('interleaved session and manual changes color only surviving session net differences', () => {
  const session={source:'session'}, other={source:'other_session',source_title:'Session B'}, manual={source:'manual'};
  const [before,after]=attributedSpans('red wide hall','gold narrow lobby',[
    {after:'blue wide hall',origin:session}, {after:'blue narrow hall',origin:other},
    {after:'blue narrow lobby',origin:manual}, {after:'gold narrow lobby',origin:session},
  ]);
  for (const [spans,term,origin] of [
    [before,'red',session],[before,'wide',other],[before,'hall',manual],
    [after,'gold',session],[after,'narrow',other],[after,'lobby',manual],
  ]) assert(spans.some(span=>span.text.includes(term) && span.origin===origin), term);
  const neutral=attributedSpans('restored','restored',[
    {after:'temporary',origin:session},{after:'restored',origin:other},
  ]).flat();
  assert(neutral.every(span=>span.origin===undefined));
});
