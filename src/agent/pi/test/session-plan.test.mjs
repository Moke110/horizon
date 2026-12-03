import assert from "node:assert/strict";
import { mkdtemp, rm } from "node:fs/promises";
import { join } from "node:path";
import test from "node:test";
import { sessionPlan } from "../src/session-plan.ts";

test("only the owning main agent can edit a plan that survives reopening", async () => {
  const directory = await mkdtemp(join(process.env.TEMP, "plan-"));
  try {
    const owner = sessionPlan(directory, "session-a", "char-main");
    await owner.apply("create-1", {action:"create", id:"collect", text:"Collect evidence"});
    for (const [role, target] of [["char-writer","session-a"], ["char-main","session-b"]]) {
      await assert.rejects(sessionPlan(directory, "session-a", role).apply("clear-1", {action:"clear", sessionId:target}));
    }
    assert.equal((await owner.read())[0].text, "Collect evidence");
  } finally {
    await rm(directory, {recursive:true, force:true});
  }
});
