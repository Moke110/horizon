import assert from 'node:assert/strict';
import test from 'node:test';
import {hasStoredToolResult,interruptedStrictRelease} from '../../src/agent/pi/src/strict-recovery.ts';

test('pending file releases require reconciliation instead of replay', () => {
  const result = interruptedStrictRelease('strict_output',{action:'files'});
  assert.equal(result.error_code,'strict_release_unconfirmed');
  assert.match(result.message,/confirm/i);
  assert.equal(interruptedStrictRelease('strict_output',{action:'conclusion'}),null);
  assert.equal(interruptedStrictRelease('conversation_questions',{action:'clarify'}),null);
  assert.equal(interruptedStrictRelease('read_file',{}),null);
});

test('a stored tool result preserves the original release and never dispatches the tool again', () => {
  const receipt = {role:'toolResult',toolCallId:'release-a',content:[{type:'text',text:'{"status":"released"}'}]};
  assert.equal(hasStoredToolResult([receipt], 'release-a'), true);
  assert.equal(hasStoredToolResult([receipt], 'release-b'), false);
  assert.equal(hasStoredToolResult([{role:'assistant',toolCallId:'release-a'}], 'release-a'), false);
});
