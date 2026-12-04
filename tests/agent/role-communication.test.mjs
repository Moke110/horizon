import test from "node:test";
import assert from "node:assert/strict";
import { delivery } from "../../src/agent/skills/horizon-run/communication.mjs";

test("a recipient can pass an ordered original value into a typed tool", () => {
  const inbox = delivery("char-executor", [
    {type:"material-list", value:{ids:["B","A"]}},
    {type:"evidence-gap", value:{question:"Where?"}}
  ]);
  assert.deepEqual(inbox.select(0, ["ids"], "material-ids"), ["B","A"]);
  assert.throws(() => inbox.select(1, ["question"], "material-ids"));
  assert.throws(() => delivery("char-executor", [{type:"material-list", value:{ids:[7]}}]));
});
test("an article assignment can request either Writer outcome, never both", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  const article = [{type:"article-selection",value:{topic:"One",materials:[]}}];
  for (const required of [[], ["article-draft"], ["evidence-gap"]]) {
    assert.doesNotThrow(() => validateAssignment("char-executor", article, required));
  }
  assert.throws(() => validateAssignment("char-executor", article, ["article-draft","evidence-gap"]), /article-draft or evidence-gap/);
});
test("a reserved result requires its declared assignment input before dispatch", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  assert.throws(() => validateAssignment("char-executor", [], ["article-draft"]), /article-selection/);
  assert.throws(() => validateAssignment("char-executor", [], ["article-review"]), /char-reviewer.*article-draft/);
  assert.doesNotThrow(() => validateAssignment("char-executor", [], []));
  assert.doesNotThrow(() => validateAssignment("char-executor", [], ["evidence-gap"]));
});

test("bound assignments reject extra required outputs before launch", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  for (const [role,input,output] of [
    ["char-executor","material-list","article-selection"],
    ["char-reviewer","article-draft","article-review"],
    ["char-executor","report-reconciliation-request","report-reconciliation"],
  ]) {
    assert.throws(() => validateAssignment(role,[{type:input}],[output,"evidence-gap"]), new RegExp("only " + output));
    assert.doesNotThrow(() => validateAssignment(role,[{type:input}],[output]));
  }
});

test("runtime declares only Main, Executor and Reviewer", async () => {
  const { roles } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  assert.deepEqual(Object.keys(roles).sort(), ["char-executor", "char-main", "char-reviewer"]);
  assert.ok(!roles["char-executor"].tools.includes("delegate"));
});

test("Executor candidates and Reviewer findings use the two-element result contract", async () => {
  const { parseChildResult } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  assert.deepEqual(parseChildResult("char-executor", '[true, "draft"]'), [true, "draft"]);
  assert.deepEqual(parseChildResult("char-reviewer", '[false, {"issues":[]}]'), [false, {issues:[]}]);
  assert.throws(() => parseChildResult("char-reviewer", '[true, "draft"]'), /Invalid child result/);
  assert.throws(() => parseChildResult("char-executor", '[true]'), /Invalid child result/);
});
