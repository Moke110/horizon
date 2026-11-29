import test from "node:test";
import assert from "node:assert/strict";
import { delivery } from "../skills/horizon-run/communication.mjs";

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
  const { validateAssignment } = await import("../skills/horizon-run/communication.mjs");
  const article = [{type:"article-selection",value:{topic:"One",materials:[]}}];
  for (const required of [[], ["article-draft"], ["evidence-gap"]]) {
    assert.doesNotThrow(() => validateAssignment("char-writer", article, required));
  }
  assert.throws(() => validateAssignment("char-writer", article, ["article-draft","evidence-gap"]), /article-draft or evidence-gap/);
});
