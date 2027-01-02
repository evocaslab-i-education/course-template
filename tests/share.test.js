// The share file: what it takes from the log, and what never gets into it.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const { shareOf, text, week } = require("../template/tools/course_share.js");

const blocks = [
  { names: ["c/one", "c/first"], version: 2 },
  { names: ["c/two"], version: 1 },
];
const quizzed = [{ names: ["c/one", "c/first"], questions: [["run", 1], ["line", 3]] }];
let id = 0;
const answer = (q, day, result, more = {}) => ({
  id: `id${(id += 1)}`,
  type: "answer",
  q,
  rev: 1,
  at: `${day}T10:11:12Z`,
  day,
  result,
  ...more,
});
const mark = (block, done, more = {}) => ({
  id: `id${(id += 1)}`,
  type: "block",
  block,
  done,
  at: "2027-01-05T10:11:12Z",
  day: "2027-01-05",
  ...more,
});

test("a week is the week of ISO 8601", () => {
  assert.deepStrictEqual(["2027-01-01", "2027-01-04", "2026-12-31", "2028-12-31"].map(week), [
    "2026-W53",
    "2027-W01",
    "2026-W53",
    "2028-W52",
  ]);
});

test("a question says how the first try went, and a week later", () => {
  const events = [
    answer("c/one#run", "2027-01-05", "right"),
    answer("c/first#run", "2027-01-04", "wrong", { pick: ["b"] }),
    answer("c/one#run", "2027-01-11", "wrong", { pick: ["c"] }),
    mark("c/one", true, { version: 1 }),
  ];
  assert.deepStrictEqual(shareOf(events, "c", blocks, quizzed), {
    format: "course-share/1",
    course: "c",
    blocks: [{ block: "c/one", version: 1, finished: true }],
    answers: [{ block: "c/one", q: "run", rev: 1, tries: 3, first: "wrong", pick: ["b"], week: "2027-W01", later: "wrong" }],
  });
});

test("less than a week later says nothing about later", () => {
  const events = [answer("c/one#run", "2027-01-04", "right"), answer("c/one#run", "2027-01-10", "right")];
  assert.strictEqual("later" in shareOf(events, "c", blocks, quizzed).answers[0], false);
});

test("no name, no typed text, no time and nothing of another course gets in", () => {
  const events = [
    answer("c/one#run", "2027-01-04", "wrong", { pick: ["my name is Olena", "b"], note: "Olena", seed: 7 }),
    answer("c/one#Olena", "2027-01-04", "wrong"),
    answer("c/one#line", "2027-01-04", "wrong"),
    answer("other/one#run", "2027-01-04", "wrong"),
    answer("c/one#run", "2027-01-04", "Olena"),
    mark("other/one", true),
    { id: "x", type: "note", at: "2027-01-04T10:00:00Z", text: "Olena" },
  ];
  const share = shareOf(events, "c", blocks, quizzed);
  assert.deepStrictEqual(share.blocks, [{ block: "c/one", version: 2, finished: false }]);
  assert.deepStrictEqual(share.answers.map((one) => [one.q, one.pick]), [["run", ["b"]]]);
  const file = text(share);
  for (const private_ of ["Olena", "other", "10:11", "2027-01-04", "seed", "id"]) {
    assert.ok(!file.includes(private_), `${private_} in ${file}`);
  }
  assert.deepStrictEqual(JSON.parse(file), share);
});

test("exercises count, by the newest version of their block", () => {
  const exercise = (rev, result) => ({ ...answer("c/two#exercise-1", "2027-01-04", result), type: "exercise", rev });
  const share = shareOf([exercise(1, "right"), exercise(2, "wrong")], "c", blocks, quizzed);
  assert.deepStrictEqual(
    share.answers.map((one) => [one.q, one.rev, one.tries, one.first]),
    [["exercise-1", 2, 1, "wrong"]],
  );
});

test("a mark that was taken back is no finished block, and an empty log shares nothing", () => {
  assert.strictEqual(shareOf([mark("c/two", true), mark("c/two", false)], "c", blocks, quizzed), null);
  assert.strictEqual(shareOf([], "c", blocks, quizzed), null);
  assert.deepStrictEqual(shareOf([mark("c/two", true)], "c", blocks, quizzed).answers, []);
});
