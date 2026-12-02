import test from "node:test";
import assert from "node:assert/strict";
import { delivery } from "../../src/agent/skills/horizon-run/communication.mjs";

test("a recipient can pass an ordered original value into a typed tool", () => {
  const inbox = delivery("char-writer", [
    {type:"material-list", value:{ids:["B","A"]}},
    {type:"evidence-gap", value:{question:"Where?"}}
  ]);
  assert.deepEqual(inbox.select(0, ["ids"], "material-ids"), ["B","A"]);
  assert.throws(() => inbox.select(1, ["question"], "material-ids"));
  assert.throws(() => delivery("char-writer", [{type:"material-list", value:{ids:[7]}}]));
});
test("an article assignment can request either Writer outcome, never both", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  const article = [{type:"article-selection",value:{topic:"One",materials:[]}}];
  for (const required of [[], ["article-draft"], ["evidence-gap"]]) {
    assert.doesNotThrow(() => validateAssignment("char-writer", article, required));
  }
  assert.throws(() => validateAssignment("char-writer", article, ["article-draft","evidence-gap"]), /article-draft or evidence-gap/);
});
test("a reserved result requires its declared assignment input before dispatch", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  assert.throws(() => validateAssignment("char-writer", [], ["article-draft"]), /article-selection/);
  assert.throws(() => validateAssignment("char-editor", [], ["article-review"]), /char-reviewer.*article-draft/);
  assert.doesNotThrow(() => validateAssignment("char-writer", [], []));
  assert.doesNotThrow(() => validateAssignment("char-retriever", [], ["evidence-gap"]));
});

test("bound assignments reject extra required outputs before launch", async () => {
  const { validateAssignment } = await import("../../src/agent/skills/horizon-run/communication.mjs");
  for (const [role,input,output] of [
    ["char-editor","material-list","article-selection"],
    ["char-reviewer","article-draft","article-review"],
    ["char-librarian","report-reconciliation-request","report-reconciliation"],
  ]) {
    assert.throws(() => validateAssignment(role,[{type:input}],[output,"evidence-gap"]), new RegExp("only " + output));
    assert.doesNotThrow(() => validateAssignment(role,[{type:input}],[output]));
  }
});

test("Writer can forward its host-issued conflict by index while selection inputs stay role-checked", async () => {
  const {selectInstance, validateChildDelivery} = await import("../../src/agent/skills/horizon-run/communication.mjs");
  const selection = {type:"article-selection", value:{topic:"Units", materials:[]}};
  const conflict = {type:"reference-conflict", value:{version_id:"v",code_ids:["a","b"],question:"Which?"}};
  validateChildDelivery("char-writer",{instances:[selection],requiredTypes:["article-draft"]},[conflict]);
  const inbox = [selection, conflict];
  assert.deepEqual(selectInstance("char-writer", inbox, 1, 1, [], "reference-conflict"), conflict.value);
  assert.throws(()=>selectInstance("char-writer", inbox, 2, 1, [], "reference-conflict"));
});
