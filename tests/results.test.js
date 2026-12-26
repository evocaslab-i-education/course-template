// The exercises of a block page: their last results, and the links that open a file in an editor.
// Run by tests/test_course_progress.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const { reasonOf, states, opener } = require(path.join(__dirname, "..", "template", "tools", "course_results.js"));

const event = (q, result) => ({ type: "exercise", q, result });

test("the last result of an exercise counts, under the old name of its block too", () => {
  const events = [
    event("c/old#exercise-1", "right"),
    event("c/one#exercise-2", "right"),
    event("c/one#exercise-2", "wrong"),
    event("c/two#exercise-3", "right"),
    { type: "hint", q: "c/one#exercise-4", n: 1 },
  ];
  assert.deepStrictEqual([...states(events, ["c/one", "c/old"])], [["1", "right"], ["2", "wrong"]]);
});

test("a reason stands only beside an exercise that did not pass", () => {
  const why = { "c/one#exercise-2": "x.py:3: assert 0 == 4", "c/one#exercise-1": "old", "c/one#exercise-3": 7 };
  assert.strictEqual(reasonOf(why, ["c/old", "c/one"], "2", "wrong"), "x.py:3: assert 0 == 4");
  assert.strictEqual(reasonOf(why, ["c/one"], "1", "right"), "");
  assert.strictEqual(reasonOf(why, ["c/one"], "3", "wrong"), "", "no text");
  assert.strictEqual(reasonOf(why, ["c/one"], "4", "wrong"), "");
  assert.strictEqual(reasonOf(undefined, ["c/one"], "2", "wrong"), "", "an older course.py serve");
});

test("a link to an editor keeps a path with spaces and signs", () => {
  assert.strictEqual(
    opener("vscode", "/home/a b/c#1", "blocks/one/x.py", "3"),
    "vscode://file/home/a%20b/c%231/blocks/one/x.py:3",
  );
  assert.strictEqual(opener("zed", "C:\\x", "blocks/one/x.rs", "1"), "zed://file/C:/x/blocks/one/x.rs:1");
});
