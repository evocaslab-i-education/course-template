// The repetition ladder and the list of today. Run by tests/test_course_progress.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const schedule = require(path.join(__dirname, "..", "template", "tools", "course_schedule.js"));
const vectors = require("./vectors/schedule.json");
const { unfinished, withPage } = require(path.join(__dirname, "..", "template", "tools", "course_home.js"));

const dayAfter = (day, count) => new Date(Date.parse(`${day}T00:00:00Z`) + count * 864e5).toISOString().slice(0, 10);
let made = 0;
const event = (q, day, result, rev = 1) => {
  made += 1;
  return { id: `e${String(made).padStart(6, "0")}`, at: `${day}T10:00:00Z`, day, type: "answer", q, rev, result };
};
const question = (block, id, rev = 1, was = []) => ({
  q: `${block}#${id}`,
  names: [block, ...was].map((name) => `${name}#${id}`),
  rev,
  block,
});

test("a failed exercise comes back from the next day, until it passes", () => {
  const blocks = [{ names: ["c/a", "c/old"] }];
  const check = (q, day, result) => ({ ...event(q, day, result), type: "exercise" });
  const events = [
    check("c/old#exercise-1", "2026-01-01", "wrong"),
    check("c/a#exercise-2", "2026-01-01", "wrong"),
    check("c/a#exercise-2", "2026-01-02", "right"),
    check("c/a#exercise-3", "2026-01-09", "wrong"),
    check("c/gone#exercise-1", "2026-01-01", "wrong"),
  ];
  const waiting = (today) => unfinished(blocks, events, today).map((one) => one.number);
  assert.deepStrictEqual(waiting("2026-01-09"), ["1"]);
  assert.deepStrictEqual(waiting("2026-01-10"), ["1", "3"]);
});

test("a block of a course that is not public yet is not offered: it has no page", () => {
  const blocks = [{ names: ["c/a"], url: "blocks/a/en.html" }, { names: ["d/closed"], url: "" }];
  assert.deepStrictEqual(withPage(blocks).map((one) => one.names[0]), ["c/a"]);
});

test("the shared vectors of the ladder", () => {
  for (const vector of vectors) {
    const events = vector.answers.map(([day, result]) => event("c/a#q", day, result));
    const found = schedule.track(events);
    assert.deepStrictEqual(
      { step: found.step, due: found.due, learned: found.learned },
      { step: vector.step, due: vector.due, learned: vector.learned },
      vector.name,
    );
  }
});

const quizzed = (key, ids, was = []) => ({ names: [key, ...was], questions: ids.map((id) => [id, 1]) });

test("weakest blocks: enough answers and a missed one, the largest share first", () => {
  const blocks = [
    quizzed("c/few", ["1", "2", "3"]),
    quizzed("c/good", ["1", "2", "3"]),
    quizzed("c/some", ["1", "2", "3", "4"]),
    quizzed("c/most", ["1", "2", "3"], ["c/old"]),
  ];
  const of = (block, results) => results.map((result, at) => event(`${block}#${at + 1}`, "2026-01-01", result));
  const events = [
    ...of("c/few", ["wrong", "wrong"]),
    ...of("c/good", ["right", "right", "right"]),
    ...of("c/some", ["wrong", "right", "right", "right"]),
    ...of("c/old", ["partly", "wrong", "right"]),
  ];
  const found = schedule.weakest(blocks, events);
  assert.deepStrictEqual(
    found.map((one) => [one.block.names[0], one.missed, one.answered]),
    [["c/most", 2, 3], ["c/some", 1, 4]],
  );
});

test("weakest blocks: the first answer of the last day counts, an old revision does not", () => {
  const blocks = [quizzed("c/a", ["1", "2", "3"])];
  const right = ["1", "2", "3"].map((id) => event(`c/a#${id}`, "2026-01-01", "right"));
  const retried = [event("c/a#1", "2026-01-02", "wrong"), event("c/a#1", "2026-01-02", "right")];
  assert.strictEqual(schedule.weakest(blocks, [...right, ...retried]).length, 1);
  assert.deepStrictEqual(schedule.weakest(blocks, [...right, ...retried, event("c/a#1", "2026-01-03", "right")]), []);
  const newer = [{ names: ["c/a"], questions: [["1", 2], ["2", 1], ["3", 1]] }];
  assert.deepStrictEqual(schedule.weakest(newer, [...right, ...retried]), []);
});

test("only what was answered and is due appears: wrong first, then the most overdue", () => {
  const questions = ["new", "late", "later", "wrong", "not-due"].map((id) => question("c/a", id));
  const events = [
    event("c/a#late", "2026-01-01", "right"),
    event("c/a#later", "2026-01-05", "right"),
    event("c/a#wrong", "2026-01-09", "wrong"),
    event("c/a#not-due", "2026-01-10", "right"),
  ];
  const plan = schedule.plan(questions, events, "2026-01-10", 20);
  assert.deepStrictEqual(plan.turns.map((one) => one.q), ["c/a#wrong", "c/a#late", "c/a#later"]);
  assert.strictEqual(plan.waiting, 0);
});

test("one block does not follow itself while another waits", () => {
  const questions = ["1", "2", "3"].map((id) => question("c/a", id)).concat(question("c/b", "4"));
  const events = questions.map((one, at) => event(one.q, `2026-01-0${at + 1}`, "right"));
  const plan = schedule.plan(questions, events, "2026-02-01", 20);
  assert.deepStrictEqual(plan.turns.map((one) => one.block), ["c/a", "c/b", "c/a", "c/a"]);
});

test("a higher rev starts one question again, and an old name keeps its history", () => {
  const events = ["kept", "changed"].map((id) => event(`old/a#${id}`, "2026-01-01", "right"));
  const questions = [question("c/a", "kept", 1, ["old/a"]), question("c/a", "changed", 2, ["old/a"])];
  const plan = schedule.plan(questions, events, "2026-02-01", 20);
  assert.deepStrictEqual(plan.turns.map((one) => one.q), ["c/a#kept"]);
});

test("the limit of a day counts what was repeated today", () => {
  const questions = Array.from({ length: 30 }, (_, at) => question("c/a", `q${at}`));
  const events = questions.map((one) => event(one.q, "2026-01-01", "right"));
  const first = schedule.plan(questions, events, "2026-01-03", 10);
  assert.deepStrictEqual([first.turns.length, first.waiting], [10, 20]);
  events.push(...first.turns.slice(0, 4).map((one) => event(one.q, "2026-01-03", "right")));
  const second = schedule.plan(questions, events, "2026-01-03", 10);
  assert.deepStrictEqual([second.turns.length, second.waiting], [6, 20]);
});

test("sixty days with a fixed clock: the ladder, the limit and a block that is learned", () => {
  const questions = Array.from({ length: 45 }, (_, at) => question(`c/${at % 3}`, `q${at}`));
  // Every question is met in its block on the first day; q0 is missed once, on its third repeat.
  const events = questions.map((one) => event(one.q, "2026-03-01", "right"));
  const seen = new Map();
  for (let day = 1; day <= 60; day += 1) {
    const today = dayAfter("2026-03-01", day);
    const plan = schedule.plan(questions, events, today, 20);
    assert.ok(plan.turns.length <= 20, today);
    for (const one of plan.turns) {
      const days = seen.get(one.q) ?? [];
      days.push(day);
      seen.set(one.q, days);
      events.push(event(one.q, today, one.q === "c/0#q0" && days.length === 3 ? "wrong" : "right"));
    }
    // Nothing more today, also when questions wait.
    assert.strictEqual(schedule.plan(questions, events, today, 20).turns.length, 0, today);
  }
  // A question of the first batch: 1, then 3, 7, 21 days later.
  assert.deepStrictEqual(seen.get("c/1#q1").slice(0, 4), [1, 4, 11, 32]);
  assert.deepStrictEqual(seen.get("c/0#q0").slice(0, 5), [1, 4, 11, 12, 15]);
  assert.strictEqual(seen.size, 45);
  const standing = schedule.standing(questions, events, "2026-04-30");
  assert.strictEqual(standing.learned, true);
});

test("a block is learned with every item, and can ask for review", () => {
  const questions = ["a", "b"].map((id) => question("c/a", id));
  const events = ["2026-01-01", "2026-01-02", "2026-01-05"].map((day) => event("c/a#a", day, "right"));
  assert.deepStrictEqual(schedule.standing(questions, events, "2026-01-05"), { learned: false, review: false });
  events.push(...["2026-01-01", "2026-01-02", "2026-01-05"].map((day) => event("c/a#b", day, "right")));
  assert.deepStrictEqual(schedule.standing(questions, events, "2026-01-05"), { learned: true, review: false });
  assert.deepStrictEqual(schedule.standing(questions, events, "2026-03-01"), { learned: true, review: true });
});

test("a wrong answer comes again after three others, or else once at the end of the run", () => {
  const { repeat } = require(path.join(__dirname, "..", "template", "tools", "course_quiz.js"));
  const turns = ["a", "b", "c", "d", "e"];
  repeat(turns, 0);
  assert.deepStrictEqual(turns, ["a", "b", "c", "d", "a", "e"]);
  repeat(turns, 3);
  assert.deepStrictEqual(turns, ["a", "b", "c", "d", "a", "e", "d"]);
  // Wrong again at the end: it waits for tomorrow, the run ends.
  repeat(turns, 6);
  assert.strictEqual(turns.length, 7);
  const one = ["a"];
  repeat(one, 0);
  repeat(one, 1);
  assert.deepStrictEqual(one, ["a", "a"]);
  // A learner who is wrong every time still reaches the end: two tries of each question.
  const all = ["a", "b", "c", "d", "e"];
  for (let at = 0; at < all.length && at < 100; at += 1) repeat(all, at);
  assert.strictEqual(all.length, 10);
});

test("another course is named without a number; a removed question of a block on this site is not", () => {
  const events = [
    event("other/x#a", "2026-01-01", "right"),
    event("other/x#b", "2026-01-01", "wrong"),
    event("late/x#c", "2026-01-09", "right"),
    event("basics/here#gone", "2026-01-01", "right"),
    event("basics/no-quiz#gone", "2026-01-01", "right"),
    event("c/a#gone", "2026-01-01", "right"),
    event("c/a#q", "2026-01-01", "right"),
  ];
  const questions = [question("c/a", "q"), question("basics/here", "q")];
  const blocks = ["c/a", "basics/here", "basics/no-quiz"];
  assert.deepStrictEqual(schedule.others(questions, events, ["c"], "2026-01-09", blocks), ["other"]);
});

test("practice of questions that were not due does not use up the day", () => {
  const ids = Array.from({ length: 25 }, (_, at) => `q${at}`);
  const questions = ids.map((id) => question("c/a", id));
  // Twenty are answered on two days, so they are due on the 5th; five are overdue since January 2.
  const events = ids.slice(0, 20).flatMap((id) => [
    event(`c/a#${id}`, "2026-01-01", "right"),
    event(`c/a#${id}`, "2026-01-02", "right"),
    event(`c/a#${id}`, "2026-01-03", "right"),
  ]);
  events.push(...ids.slice(20).map((id) => event(`c/a#${id}`, "2026-01-01", "right")));
  const plan = schedule.plan(questions, events, "2026-01-03", 20);
  assert.deepStrictEqual([plan.turns.length, plan.done, plan.waiting], [5, 0, 0]);
});

test("the plan says how many of today are done", () => {
  const questions = Array.from({ length: 30 }, (_, at) => question("c/a", `q${at}`));
  const events = questions.map((one) => event(one.q, "2026-01-01", "right"));
  events.push(...questions.slice(0, 20).map((one) => event(one.q, "2026-01-03", "right")));
  const plan = schedule.plan(questions, events, "2026-01-03", 20);
  assert.deepStrictEqual([plan.turns.length, plan.done, plan.waiting], [0, 20, 10]);
});

test("the day is cut by what is most urgent, then mixed", () => {
  const questions = ["1", "2", "3"].map((id) => question("c/a", id)).concat(question("c/b", "4"));
  const events = questions.map((one, at) => event(one.q, `2026-01-0${at + 1}`, "right"));
  const plan = schedule.plan(questions, events, "2026-02-01", 2);
  assert.deepStrictEqual(plan.turns.map((one) => one.q), ["c/a#1", "c/a#2"]);
});

test("a warm-up without answers is the first questions", () => {
  const questions = ["1", "2", "3", "4"].map((id) => question("c/a", id));
  assert.deepStrictEqual(schedule.warm(questions, [], "2026-01-01", 3).map((one) => one.q), ["c/a#1", "c/a#2", "c/a#3"]);
});

test("a warm-up takes what is due, then what is new, then what is due soonest", () => {
  const questions = ["later", "soon", "due", "new", "wrong"].map((id) => question("c/a", id));
  const events = [
    event("c/a#later", "2026-01-08", "right"),
    event("c/a#later", "2026-01-09", "right"),
    event("c/a#soon", "2026-01-09", "right"),
    event("c/a#due", "2026-01-01", "right"),
    event("c/a#wrong", "2026-01-08", "wrong"),
  ];
  const asked = (count) => schedule.warm(questions, events, "2026-01-09", count).map((one) => one.q.split("#")[1]);
  assert.deepStrictEqual(asked(3), ["wrong", "due", "new"]);
  assert.deepStrictEqual(asked(5), ["wrong", "due", "new", "soon", "later"]);
});
