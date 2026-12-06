import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import test from "node:test";
import { DatabaseSync } from "node:sqlite";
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

test("a completed workspace upgrade can archive successive plans without losing older summaries", async () => {
  const root = await mkdtemp(join(process.env.TEMP, "migrated-plan-"));
  try {
    const marker = new DatabaseSync(join(root, "horizon.sqlite3"));
    marker.exec("CREATE TABLE storage_upgrade_workspace(source TEXT PRIMARY KEY); INSERT INTO storage_upgrade_workspace VALUES ('legacy')");
    marker.close();
    const database = new DatabaseSync(join(root, "todos.sqlite"));
    database.exec("CREATE TABLE summary(session TEXT PRIMARY KEY, items TEXT NOT NULL)");
    database.prepare("INSERT INTO summary VALUES (?,?)").run("session", JSON.stringify([{id:"previous"}]));
    database.close();
    for (const id of ["first", "second"]) {
      const plan = sessionPlan(root, "session", "char-main");
      await plan.apply(id,{action:"create",id,text:id,acceptance:"checked"});
      await plan.apply(id+"-dispatch",{action:"dispatch",id,executor:"reviewer"});
      await plan.apply(id+"-report",{action:"report",id,dispatchId:id+"-dispatch",report:"checked"});
      await plan.apply(id+"-done",{action:"update",id,status:"done",evidence:"checked"});
      await plan.apply(id+"-clear",{action:"clear"});
    }
    assert.deepEqual(sessionPlan(root,"session","char-main").summaries().map(items => items[0].id),
      ["previous", "first", "second"]);
  } finally { await rm(root,{recursive:true,force:true}); }
});