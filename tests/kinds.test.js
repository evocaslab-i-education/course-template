// The rules of the question types. Run by tests/test_course_kinds.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const tools = (name) => require(path.join(__dirname, "..", "template", "tools", name));
const { same, mix, value } = tools("course_kinds.js");
const { order } = tools("course_quiz.js");
const schedule = tools("course_schedule.js");

test("output: line ends, spaces at the end of a line and empty lines at the end are ignored", () => {
  assert.ok(same("a\r\n  c  \r\n\n\n", "a\n  c\n"));
  assert.ok(same("a\t\nb", "a\nb"));
  for (const other of ["A\n  c", "a\n c", "a  c", "a\n\n  c", "\na\n  c", " a\n  c"]) {
    assert.ok(!same(other, "a\n  c"), JSON.stringify(other));
  }
});

test("open questions do not decide whether a block is learned", () => {
  const events = ["2026-01-01", "2026-01-02", "2026-01-05"].map((day, at) => ({
    id: `e${at}`, at: `${day}T10:00:00Z`, day, type: "answer", q: "c/a#x", rev: 1, result: "right",
  }));
  const closed = { q: "c/a#x", names: ["c/a#x"], rev: 1, block: "c/a" };
  const open = { q: "c/a#y", names: ["c/a#y"], rev: 1, block: "c/a", open: true };
  assert.strictEqual(schedule.standing([closed, open], events, "2026-01-05").learned, true);
  assert.strictEqual(schedule.standing([open], events, "2026-01-05").learned, false);
});

test("order: the lines never start in the right order, and the same seed gives the same start", () => {
  const cases = [
    [["a", "b"], ["a", "b"]],
    [["b", "a", "c"], ["a", "b", "c"]],
    [["a", "x", "b"], ["a", "b"]],
    [["}", "{", "}"], ["{", "}", "}"]],
  ];
  for (const [shown, right] of cases) {
    for (let seed = 0; seed < 400; seed += 1) {
      const at = mix(order, seed, "q", shown, right);
      assert.deepStrictEqual([...at].sort(), shown.map((_, i) => i), "every line once");
      const kept = at.map((i) => shown[i]).filter((line) => right.includes(line));
      assert.notDeepStrictEqual(kept, right, `${shown} with seed ${seed}`);
      assert.deepStrictEqual(mix(order, seed, "q", shown, right), at);
    }
  }
  // Lines that are all the same cannot be mixed; the call still ends.
  assert.strictEqual(mix(order, 1, "q", ["}", "}"], ["}", "}"]).length, 2);
});

test("output: a letter and its accent are one letter, and a non-breaking space is a space", () => {
  assert.ok(same("e\u0301 a", "\u00e9\u00a0a"));
  assert.ok(same("a\u00a0\nb", "a\nb"));
});

test("number: spaces, a decimal comma and the declared unit are accepted, another unit is not", () => {
  const cases = JSON.parse(require("node:fs").readFileSync(path.join(__dirname, "vectors", "numbers.json"), "utf8"));
  for (const { typed, value: expected } of cases) assert.strictEqual(value(typed, ["Wh", "Вт·год"]), expected, typed);
});
