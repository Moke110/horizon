import assert from 'node:assert/strict';
import {mkdir, mkdtemp} from 'node:fs/promises';
import {resolve} from 'node:path';
import {test} from 'node:test';
import {sessionPlan} from '../../src/agent/pi/dist/session-plan.js';

test('planning appends a goal and sub-tasks, and starting work locks the goal', async () => {
  await mkdir('tmp/tests/425', {recursive:true});
  const directory = await mkdtemp(resolve('tmp/tests/425/run-'));
  const store = sessionPlan(directory, 'session', 'char-main');
  const goal = {id:'task', text:'Deliver', executor:'Coordinator', acceptance:'Delivered'};
  const subtask = {id:'subtask', text:'Write', executor:'Writer', acceptance:'Readable'};
  await store.apply('create', {action:'create_task', goal, subtasks:[subtask]});
  await store.apply('adjust', {action:'edit_item', id:'task', text:'Deliver revision', evidence:'New input'});
  await store.apply('dispatch', {action:'dispatch', id:'subtask', executor:'char-executor'});
  await assert.rejects(store.apply('late-edit', {action:'edit_item', id:'task', text:'Change', evidence:'New input'}), /locked/i);
  await assert.rejects(store.apply('late-subtask', {action:'edit_item', id:'subtask', text:'Change', evidence:'New input'}), /locked/i);
  const saved = sessionPlan(directory, 'session', 'char-main').read();
  assert.equal(saved.find(item => item.id === 'task').text, 'Deliver revision');
  assert.equal(saved.find(item => item.id === 'task').status, 'in-progress');
  assert.equal(saved.find(item => item.id === 'subtask').status, 'in-progress');
  assert.equal(saved.find(item => item.id === 'subtask').executor, 'Writer');
});


test('open tasks retain change reasons and terminal tasks reject new work', async () => {
  await mkdir('tmp/tests/425', {recursive:true});
  const directory = await mkdtemp(resolve('tmp/tests/425/run-'));
  const store = sessionPlan(directory, 'session', 'char-main');
  const goal = {id:'task', text:'Deliver', executor:'Coordinator', acceptance:'Delivered'};
  const subtask = {id:'subtask', text:'Write', executor:'Writer', acceptance:'Readable'};
  await store.apply('legacy', {action:'create', id:'legacy', text:'Old plan', acceptance:'Verified'});
  await store.apply('create', {action:'create_task', goal, subtasks:[subtask]});
  await assert.rejects(store.apply('premature', {action:'dispatch_acceptance', id:'task', executor:'char-executor',executorName:'Independent'}), /terminal/i);
  await store.apply('edit', {action:'edit_item', id:'subtask', executor:'Another writer', evidence:'Availability'});
  await store.apply('remove', {action:'remove_subtask', id:'subtask', evidence:'Scope changed'});
  await store.apply('check', {action:'dispatch_acceptance', id:'task', executor:'char-executor',executorName:'Independent'});
  await store.apply('finish', {action:'report_acceptance', id:'task',dispatchId:'check',childId:'check-child',
    decision:{status:'completed',evidence:'Already delivered'}});
  await assert.rejects(store.apply('append', {action:'append_subtask', taskId:'task', subtasks:[{...subtask,id:'next'}]}), /locked/i);
  const items = store.read();
  assert.equal(items.find(item=>item.id==='legacy').text, 'Old plan');
  assert.equal(items.find(item=>item.id==='task').status, 'completed');
  assert.deepEqual(items.find(item=>item.id==='subtask').changes, ['Availability','Scope changed']);
  assert.equal(items.find(item=>item.id==='subtask').status, 'removed');
});
