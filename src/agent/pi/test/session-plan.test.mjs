import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import test from "node:test";
import { sessionPlan } from "../src/session-plan.ts";

test("only the owning main agent can edit a plan that survives reopening", async () => {
  const directory = await mkdtemp(join(process.env.TEMP, "plan-"));
  try {
    const owner = sessionPlan(directory, "session-a", "char-main");
    await owner.apply("create-1", {action:"create", id:"collect", text:"Collect evidence",acceptance:"sources"});
    for (const [role, target] of [["char-executor","session-a"], ["char-main","session-b"]]) {
      await assert.rejects(sessionPlan(directory, "session-a", role).apply("clear-1", {action:"clear", sessionId:target}));
    }
    assert.equal((await owner.read())[0].text, "Collect evidence");
  } finally {
    await rm(directory, {recursive:true, force:true});
  }
});

test("dispatch waits for accepted predecessors and binds one report to its executor", async () => {
  const directory = await mkdtemp(join(process.env.TEMP, "graph-"));
  try {
    const plan = sessionPlan(directory, "session", "char-main");
    await plan.apply("a", {action:"create", id:"a", text:"Collect", acceptance:"sources"});
    await plan.apply("b", {action:"create", id:"b", text:"Write", acceptance:"draft", dependencies:["a"]});
    await assert.rejects(plan.apply("cycle",{action:"update",id:"a",dependencies:["b"]}));
    await assert.rejects(plan.apply("early",{action:"dispatch",id:"b",executor:"writer"}));
    await plan.apply("start",{action:"dispatch",id:"a",executor:"retriever"});
    await assert.rejects(plan.apply("premature",{action:"update",id:"a",status:"done",evidence:"sources"}));
    await plan.apply("returned",{action:"report",id:"a",dispatchId:"start",report:"source A"});
    await plan.apply("accept",{action:"update",id:"a",status:"done",evidence:"source A verified"});
    const items = await plan.apply("next",{action:"dispatch",id:"b",executor:"writer"});
    assert.equal(items[1].status,"active");
  } finally { await rm(directory,{recursive:true,force:true}); }
});

test("four unsuccessful attempts retain feedback and archive terminal results before clearing", async () => {
  const directory = await mkdtemp(join(process.env.TEMP, "retry-"));
  try {
    const plan = sessionPlan(directory, "session", "char-main");
    await plan.apply("create",{action:"create",id:"a",text:"Check",acceptance:"proof"});
    await assert.rejects(plan.apply("early",{action:"clear"}));
    for (let attempt = 1; attempt <= 4; attempt++) {
      const key = "dispatch-" + attempt;
      const [item] = await plan.apply(key,{action:"dispatch",id:"a",executor:"reviewer"});
      assert.equal(item.attempts,attempt);
      await plan.apply("report-"+attempt,{action:"report",id:"a",dispatchId:key,report:"missing source"});
      const [reviewed] = await plan.apply("reject-"+attempt,{action:"update",id:"a",status:"pending",evidence:"proof missing: source absent"});
      assert.equal(reviewed.status, attempt === 4 ? "failed" : "pending");
    }
    await assert.rejects(plan.apply("extra",{action:"dispatch",id:"a",executor:"reviewer"}));
    await plan.apply("finish",{action:"clear"});
    assert.deepEqual(plan.read(),[]);
    assert.equal(sessionPlan(directory,"session","char-main").summaries()[0][0].evidence,"proof missing: source absent");
  } finally { await rm(directory,{recursive:true,force:true}); }
});
