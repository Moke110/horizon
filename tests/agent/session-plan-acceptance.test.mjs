import assert from 'node:assert/strict';
import {mkdir, mkdtemp} from 'node:fs/promises';
import {resolve} from 'node:path';
import {test} from 'node:test';
import {sessionPlan} from '../../src/agent/pi/dist/session-plan.js';

async function planForTest() {
  await mkdir('tmp/tests/426', {recursive:true});
  const directory=await mkdtemp(resolve('tmp/tests/426/run-'));
  const plan=sessionPlan(directory,'session','char-main');
  const fields=(id,executor)=>({id,text:id,executor,acceptance:'Objective evidence'});
  await plan.apply('task',{action:'create_task',goal:fields('goal','Coordinator'),subtasks:[
    fields('work','Original Executor'), fields('removed','Spare Executor'),
  ]});
  await plan.apply('dispatch',{action:'dispatch',id:'work',executor:'char-executor'});
  return plan;
}

test('at 25 percent the Executor accepts its own work and a fresh Executor accepts the goal',async()=>{
  const plan=await planForTest();
  await plan.apply('work-report',{action:'report',id:'work',dispatchId:'dispatch',report:'Actual work',
    childId:'work-child',contextPercent:25,decision:{status:'completed',evidence:'Work verified'}});
  assert.equal(plan.read().find(item=>item.id==='work').status,'completed');
  await assert.rejects(plan.apply('early-goal',{action:'dispatch_acceptance',id:'goal',executor:'char-executor',executorName:'Independent'}),/terminal/i);
  await plan.apply('remove',{action:'remove_subtask',id:'removed',evidence:'No longer needed'});
  await assert.rejects(plan.apply('reviewer',{action:'dispatch_acceptance',id:'goal',executor:'char-reviewer',executorName:'Reviewer'}),/executor/i);
  await plan.apply('goal-check',{action:'dispatch_acceptance',id:'goal',executor:'char-executor',executorName:'Independent'});
  await assert.rejects(plan.apply('reuse',{action:'report_acceptance',id:'goal',dispatchId:'goal-check',childId:'work-child',
    decision:{status:'completed',evidence:'Not independent'}}),/independent/i);
  await plan.apply('goal-report',{action:'report_acceptance',id:'goal',dispatchId:'goal-check',childId:'goal-child',
    decision:{status:'completed',evidence:'Goal independently verified'}});
  assert.equal(plan.read().find(item=>item.id==='goal').status,'completed');
});

for(const contextPercent of [25.1,undefined])test('high or missing context requires independent acceptance: '+contextPercent,async()=>{
  const plan=await planForTest();
  await plan.apply('work-report',{action:'report',id:'work',dispatchId:'dispatch',report:'Actual work',
    childId:'work-child',contextPercent,decision:{status:'completed',evidence:'Unverified'}});
  assert.equal(plan.read().find(item=>item.id==='work').status,'in-progress');
  await assert.rejects(plan.apply('manual',{action:'update',id:'work',status:'completed',evidence:'Manual bypass'}),/acceptance/i);
  await plan.apply('independent',{action:'dispatch_acceptance',id:'work',executor:'char-executor',executorName:'Independent'});
  await plan.apply('negative',{action:'report_acceptance',id:'work',dispatchId:'independent',childId:'acceptance-child',
    decision:{status:'failed',evidence:'Required artifact is absent'}});
  assert.equal(plan.read().find(item=>item.id==='work').evidence,'Required artifact is absent');
  assert.equal(plan.read().find(item=>item.id==='work').status,'failed');
  await plan.apply('repair',{action:'append_subtask',taskId:'goal',subtasks:[
    {id:'repair',text:'Repair missing artifact',executor:'Repair Executor',acceptance:'Artifact available'},
  ]});
  assert.equal(plan.read().find(item=>item.id==='repair').status,'pending');
});


test('executor interruption records failure and requires fresh goal review after a change',async()=>{
  const plan=await planForTest();
  await plan.apply('stopped',{action:'report',id:'work',dispatchId:'dispatch',unsuccessful:true,
    report:'Stopped',evidence:'Execution stopped after scope narrowed'});
  assert.equal(plan.read().find(item=>item.id==='work').evidence,'Execution stopped after scope narrowed');
  assert.equal(plan.read().find(item=>item.id==='work').status,'failed');
  await plan.apply('remove',{action:'remove_subtask',id:'removed',evidence:'Not needed'});
  await plan.apply('review1',{action:'dispatch_acceptance',id:'goal',executor:'char-executor',executorName:'Goal Executor'});
  await plan.apply('repair',{action:'append_subtask',taskId:'goal',subtasks:[
    {id:'fix',text:'Recover',executor:'Repair Executor',acceptance:'Complete the remaining work'},
  ]});
  await plan.apply('stale-review',{action:'report_acceptance',id:'goal',dispatchId:'review1',childId:'first-review',
    decision:{status:'failed',evidence:'Original exercise failed'}});
  const goal=plan.read().find(item=>item.id==='goal');
  assert.equal(goal.status,'in-progress');
  assert.match(goal.acceptanceCheck.error,/changed/);
});
