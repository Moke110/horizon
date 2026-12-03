import test from 'node:test';
import assert from 'node:assert/strict';
import {composerTrigger, matchesQuery} from '../../src/desktop/src/renderer/composerTrigger.ts';

test('match a command only at the caret after its complete query', () => {
  assert.deepEqual(composerTrigger('草稿 /cp 后文',6), {marker:'/',query:'cp',start:3,end:6});
  assert.equal(composerTrigger('草稿 /cp 后文',5), null);
  assert.equal(composerTrigger('abc/cp',6), null);
  assert.equal(matchesQuery('compact','cp'), true);
  assert.equal(matchesQuery('compact','pcx'), false);
});
