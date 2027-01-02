// The answer log (course-progress/2): merge, import, export and what happens when the storage fails.
// Run by tests/test_course_progress.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const progress = require(path.join(__dirname, "..", "template", "tools", "course_progress.js"));
const vectors = require("./vectors/merge.json");

const storage = (items = {}) => ({
  items,
  getItem: (key) => items[key] ?? null,
  setItem(key, value) {
    items[key] = String(value);
  },
  removeItem(key) {
    delete items[key];
  },
});
const full = (items = {}) => ({
  ...storage(items),
  setItem() {
    throw new Error("QuotaExceededError");
  },
});
const clock = (text = "2026-12-24T17:00:00.500Z") => {
  let now = new Date(text);
  const read = () => now;
  read.set = (later) => {
    now = new Date(later);
  };
  return read;
};
const answer = { type: "answer", q: "c/one#q", rev: 1, result: "right", seed: 7, pick: ["a"] };
const log = (...events) => JSON.stringify({ format: "course-progress/2", events });
const event = { id: "x", at: "2026-12-24T10:00:00Z", day: "2026-12-24", type: "block", block: "c/one", done: true };

test("a file from before a move still counts, and nothing in it is renamed", () => {
  const names = ["git/one", "demo/one"];
  const store = progress.createStore(storage(), clock());
  store.importText(log({ ...event, block: "demo/one" }));
  assert.strictEqual(store.marks()(names), true);
  // A mark that a page from before the move adds later, and one from the page after it.
  store.mark("demo/one", [], false);
  assert.strictEqual(store.marks()(names), false);
  store.mark("git/one", ["demo/one"], true);
  assert.strictEqual(store.marks()(names), true);
  // An older site that comes back after the move knows only the old name; its marks were never rewritten.
  assert.deepStrictEqual(
    JSON.parse(store.exportText()).events.map(({ block }) => block),
    ["demo/one", "demo/one", "git/one"],
  );
});

test("merge gives the same result in both orders", () => {
  for (const vector of vectors) {
    const ab = progress.merge(vector.a, vector.b);
    const ba = progress.merge(vector.b, vector.a);
    assert.strictEqual(progress.text(ab), progress.text(ba), vector.name);
    assert.strictEqual(progress.text(progress.merge(ab, vector.a)), progress.text(ab), vector.name);
    assert.deepStrictEqual(ab.events.map((one) => one.id), vector.ids, vector.name);
    const store = progress.createStore(storage({ "course-progress/2": progress.text(ab) }), clock());
    const done = store.marks();
    for (const [block, mark] of Object.entries(vector.done)) assert.strictEqual(done([block]), mark, vector.name);
  }
});

test("an answer is stored with an id, the time and the local day", () => {
  const box = storage();
  const store = progress.createStore(box, clock());
  assert.ok(store.add(answer));
  const [saved] = JSON.parse(box.items["course-progress/2"]).events;
  assert.match(saved.id, /^[0-9a-z]{16}$/);
  assert.strictEqual(saved.at, "2026-12-24T17:00:00Z");
  assert.match(saved.day, /^2026-12-2[45]$/);
  assert.deepStrictEqual(saved.pick, ["a"]);
});

test("a file imported twice leaves the same bytes", () => {
  const source = progress.createStore(storage(), clock());
  source.add(answer);
  source.mark("c/one", [], true);
  const file = source.exportText();

  const box = storage();
  const store = progress.createStore(box, clock("2026-12-25T09:00:00Z"));
  assert.strictEqual(store.importText(file).added, 2);
  const bytes = box.items["course-progress/2"];
  const exported = store.exportText();
  assert.strictEqual(store.importText(file).added, 0);
  assert.strictEqual(box.items["course-progress/2"], bytes);
  assert.strictEqual(store.exportText(), exported);
  assert.strictEqual(exported, file);
});

test("a malformed or newer file is refused before anything is written", () => {
  const box = storage({ "course-progress/2": log(event) });
  const before = box.items["course-progress/2"];
  const store = progress.createStore(box, clock());
  const bad = [
    "",
    "not json",
    "[]",
    "null",
    '{"format":"course-progress/1","events":[]}',
    '{"format":"course-progress/2"}',
    '{"format":"course-progress/2","events":{}}',
    log(null),
    log({ ...event, id: "" }),
    log({ ...event, id: 5 }),
    log({ ...event, at: "yesterday" }),
    log({ ...event, at: "2026-12-24T10:00:00.5Z" }),
    log({ ...event, at: "9999-99-99T99:99:99Z" }),
    log({ ...event, at: "2026-02-30T10:00:00Z" }),
    log({ ...event, day: "2026-02-30" }),
    '{"format":"course-progress/2","events":[],"aside":"text"}',
    log({ ...event, done: "yes" }),
    log({ ...event, block: undefined }),
    log({ ...event, day: undefined }),
    log({ ...answer, id: "y", at: event.at, day: event.day, rev: 0 }),
    log({ ...answer, id: "y", at: event.at, day: event.day, result: "<img src=x>" }),
    log({ ...answer, id: "y", at: event.at, day: event.day, pick: "a" }),
    log({ ...answer, id: "y", at: event.at, day: event.day, seed: -1 }),
    log(event, { ...event, id: "y", type: 3 }),
    `{"format":"course-progress/2","events":[],"deep":${"[".repeat(100000)}${"]".repeat(100000)}}`,
  ];
  for (const text of bad) {
    assert.throws(() => store.importText(text), { code: "invalid" }, text.slice(0, 80));
    assert.strictEqual(box.items["course-progress/2"], before);
  }
  assert.throws(() => store.importText('{"format":"course-progress/3","events":[]}'), { code: "newer" });
  assert.strictEqual(box.items["course-progress/2"], before);
});

test("a key named __proto__ is a key like any other", () => {
  const text = '{"format":"course-progress/2","__proto__":{"a":1},"events":[]}';
  const merged = progress.merge(progress.parse(text));
  assert.strictEqual(Object.getPrototypeOf(merged), Object.prototype);
  assert.match(progress.text(merged), /"__proto__":\{"a":1\}/);
});

test("saved progress from a newer version is left as it is", () => {
  const newer = '{"format":"course-progress/3","events":[]}';
  const box = storage({ "course-progress/2": newer });
  const store = progress.createStore(box, clock());
  assert.strictEqual(store.add(answer), false);
  assert.strictEqual(store.state().unreadable, true);
  assert.strictEqual(box.items["course-progress/2"], newer);
  assert.throws(() => store.importText(log(event)), { code: "unreadable" });
  assert.strictEqual(box.items["course-progress/2"], newer);
  assert.strictEqual(progress.parse(store.exportText()).events.length, 1);
});

test("the old marks count as done until anything newer", () => {
  const box = storage({ "course-progress/1": '{"c/one":"done","c/was":"done","c/no":"other"}' });
  const store = progress.createStore(box, clock());
  assert.strictEqual(store.marks()(["c/one"]), true);
  assert.strictEqual(store.marks()(["c/new", "c/was"]), true);
  assert.strictEqual(store.marks()(["c/no"]), false);
  assert.strictEqual(progress.parse(store.exportText()).events.length, 2);
  store.mark("c/one", [], false);
  store.mark("c/new", ["c/was"], false);
  assert.strictEqual(store.marks()(["c/one"]), false);
  assert.strictEqual(store.marks()(["c/new", "c/was"]), false);
  // Storing again brings no second copy of an old mark, and the old key is not touched.
  assert.strictEqual(progress.parse(box.items["course-progress/2"]).events.length, 4);
  assert.match(box.items["course-progress/1"], /c\/one/);
});

test("junk under the old key is no mark", () => {
  for (const junk of ["nonsense", "[1]", "null", "7"]) {
    const store = progress.createStore(storage({ "course-progress/1": junk }), clock());
    assert.strictEqual(store.marks()(["c/one"]), false, junk);
  }
});

test("the last click wins, within one second and against a fast clock", () => {
  const box = storage({ "course-progress/2": log({ ...event, at: "2026-12-25T09:00:00Z" }) });
  const store = progress.createStore(box, clock());
  store.mark("c/one", [], false);
  assert.strictEqual(store.marks()(["c/one"]), false);
  store.mark("c/one", [], true);
  assert.strictEqual(store.marks()(["c/one"]), true);
  store.mark("c/one", [], false);
  assert.strictEqual(store.marks()(["c/one"]), false);
});

test("two tabs keep the answers of both", () => {
  const box = storage();
  const first = progress.createStore(box, clock());
  const second = progress.createStore(box, clock());
  first.add(answer);
  second.add(answer);
  assert.strictEqual(progress.parse(box.items["course-progress/2"]).events.length, 2);
});

test("a failed write is told, and the export still holds the answer", () => {
  for (const box of [full(), null]) {
    const store = progress.createStore(box, clock());
    assert.strictEqual(store.add(answer), false);
    assert.strictEqual(store.state().unsaved, true);
    assert.strictEqual(progress.parse(store.exportText()).events.length, 1);
  }
});

test("clear deletes all, and an older file brings it back", () => {
  const box = storage({ "course-progress/1": '{"c/old":"done"}' });
  const store = progress.createStore(box, clock());
  store.add(answer);
  const file = store.exportText();
  store.exported();
  store.clear();
  assert.deepStrictEqual(box.items, {});
  assert.strictEqual(progress.parse(store.exportText()).events.length, 0);
  assert.strictEqual(store.importText(file).added, 2);
});

test("the export is offered after the first answers, then after 50 more or 7 days", () => {
  const now = clock();
  const store = progress.createStore(storage(), now);
  assert.strictEqual(store.offer(), false);
  store.add(answer);
  assert.strictEqual(store.offer(), true);
  store.exported();
  assert.strictEqual(store.offer(), false);
  for (let i = 0; i < 49; i += 1) store.add(answer);
  assert.strictEqual(store.offer(), false);
  store.add(answer);
  assert.strictEqual(store.offer(), true);
  store.exported();
  now.set("2026-12-31T17:00:01Z");
  assert.strictEqual(store.offer(), true);
});

const stored = (box) => JSON.parse(box.items["course-progress/2"]);

test("a far future time in a file is set aside and cannot break the log", () => {
  const box = storage();
  const store = progress.createStore(box, clock());
  const result = store.importText(log({ ...event, at: "9999-12-31T23:59:59Z" }));
  assert.strictEqual(result.aside, 1);
  assert.strictEqual(store.marks()(["c/one"]), false);
  store.mark("c/one", [], true);
  store.mark("c/one", [], false);
  assert.strictEqual(store.state().unreadable, false);
  assert.strictEqual(store.state().aside, 1);
  assert.strictEqual(progress.parse(store.exportText()).events.length, 2);
  assert.strictEqual(stored(box).aside[0].at, "9999-12-31T23:59:59Z");
});

test("one bad stored event is set aside, the rest stays and nothing is lost", () => {
  const bad = { ...event, id: "bad", at: "9999-99-99T99:99:99Z" };
  const box = storage({ "course-progress/2": log(event, bad, null) });
  const store = progress.createStore(box, clock());
  assert.strictEqual(store.marks()(["c/one"]), true);
  assert.strictEqual(store.add(answer), true);
  assert.deepStrictEqual(store.state(), { unsaved: false, unreadable: false, aside: 2 });
  assert.strictEqual(stored(box).events.length, 2);
  assert.ok(store.exportText().includes("9999-99-99T99:99:99Z"));
  // The export of such a log is a good file.
  assert.strictEqual(progress.createStore(storage(), clock()).importText(store.exportText()).added, 2);
});

test("a time set aside counts again once this device's clock reaches it", () => {
  const box = storage({ "course-progress/2": log(event) });
  const slow = clock("2026-01-01T00:00:00Z");
  const store = progress.createStore(box, slow);
  store.add(answer);
  assert.strictEqual(store.state().aside, 1);
  slow.set("2026-12-24T17:00:00Z");
  assert.strictEqual(store.state().aside, 0);
  assert.strictEqual(store.marks()(["c/one"]), true);
});

test("a click at the edge of the allowed future keeps a valid time", () => {
  const box = storage({ "course-progress/2": log({ ...event, at: "2026-12-25T17:00:00Z" }) });
  const store = progress.createStore(box, clock());
  store.mark("c/one", [], false);
  assert.strictEqual(store.state().aside, 0);
  assert.strictEqual(stored(box).events.length, 2);
});

test("a log that cannot be read is exported as it is", () => {
  for (const raw of ["not json {", '{"format":"course-progress/3","events":[]}']) {
    const store = progress.createStore(storage({ "course-progress/2": raw }), clock());
    assert.strictEqual(store.exportText(), raw);
    store.add(answer);
    const both = progress.parse(store.exportText());
    assert.strictEqual(both.events.length, 1);
    assert.deepStrictEqual(both.aside, [raw]);
  }
});

test("an import that the browser cannot write says so and changes nothing", () => {
  const store = progress.createStore(full(), clock());
  assert.strictEqual(store.importText(log(event)).saved, false);
  assert.strictEqual(progress.parse(store.exportText()).events.length, 0);
});

test("a file cannot change an event that is already here", () => {
  const mine = { ...answer, id: "a1", at: event.at, day: event.day, result: "wrong" };
  const box = storage({ "course-progress/2": log(mine) });
  const store = progress.createStore(box, clock());
  const result = store.importText(log({ ...mine, result: "right" }, event));
  assert.strictEqual(result.added, 1);
  assert.strictEqual(result.conflicts, 1);
  assert.strictEqual(stored(box).events.find((one) => one.id === "a1").result, "wrong");
});

test("an answer stays quick with 15,000 events", () => {
  const many = Array.from({ length: 15000 }, (_, at) => ({
    ...answer,
    id: `m${String(at).padStart(15, "0")}`,
    at: "2026-12-01T10:00:00Z",
    day: "2026-12-01",
    q: `c/one#q${at % 200}`,
  }));
  const box = storage({ "course-progress/2": log(...many) });
  const store = progress.createStore(box, clock());
  store.add(answer);
  const times = [];
  for (let turn = 0; turn < 9; turn += 1) {
    const start = performance.now();
    store.add(answer);
    store.state();
    store.offer();
    times.push(performance.now() - start);
  }
  times.sort((a, b) => a - b);
  // The goal is 50 ms in a browser; the bound leaves room for a loaded machine.
  assert.ok(times[4] < 100, `median ${times[4].toFixed(0)} ms`);
  assert.strictEqual(progress.parse(box.items["course-progress/2"]).events.length, 15010);
});

test("what another tab wrote is seen, and the stored bytes are those of a fresh merge", () => {
  const box = storage();
  const first = progress.createStore(box, clock());
  const second = progress.createStore(box, clock("2026-12-23T09:00:00Z"));
  first.add(answer);
  second.add(answer);
  first.add(answer);
  const saved = box.items["course-progress/2"];
  assert.strictEqual(progress.parse(saved).events.length, 3);
  assert.strictEqual(progress.text(progress.merge(progress.parse(saved))), saved);
});

test("with the clock set back, what is then in the future stops counting at once", () => {
  const now = clock();
  const store = progress.createStore(storage(), now);
  store.add(answer);
  assert.strictEqual(store.history().length, 1);
  now.set("2026-12-20T09:00:00Z");
  assert.strictEqual(store.history().length, 0);
  now.set("2026-12-24T18:00:00Z");
  assert.strictEqual(store.history().length, 1);
});
