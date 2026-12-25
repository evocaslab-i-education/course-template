// What changed since a block was finished, and the way to a block. Run by tests/test_course_progress.py.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const tools = path.join(__dirname, "..", "template", "tools");
const { unseen, missing, reach } = require(path.join(tools, "course_updates.js"));
const progress = require(path.join(tools, "course_progress.js"));

const block = {
  names: ["c/one", "c/old"],
  changes: [
    { version: 3, date: "2026-12-20" },
    { version: 2, date: "2026-12-10" },
  ],
};
const mark = (fields) => ({ type: "block", block: "c/one", day: "2026-12-01", done: true, ...fields });
const versions = (...marks) => unseen(block, marks).map((change) => change.version);

test("only a finished block has updates, and only those after its version", () => {
  assert.deepStrictEqual(versions(), []);
  assert.deepStrictEqual(versions(mark({ version: 1 })), [3, 2]);
  assert.deepStrictEqual(versions(mark({ version: 2 })), [3]);
  assert.deepStrictEqual(versions(mark({ version: 3 })), []);
  assert.deepStrictEqual(versions(mark({ version: 1, block: "c/old" })), [3, 2]);
  assert.deepStrictEqual(versions(mark({ version: 1, block: "c/two" })), []);
  assert.deepStrictEqual(versions(mark({ version: 1 }), mark({ done: false })), []);
});

test("a mark without a version, from an older site, counts by its day", () => {
  assert.deepStrictEqual(versions(mark({})), [3, 2]);
  assert.deepStrictEqual(versions(mark({ day: "2026-12-10" })), [3]);
  assert.deepStrictEqual(versions(mark({ day: "2026-12-24" })), []);
  assert.deepStrictEqual(versions(mark({ version: "2" })), [3, 2]);
  // The first log version kept no day: nothing is claimed.
  assert.deepStrictEqual(versions(mark({ day: "1970-01-01" })), []);
});

test("the highest version since the block was last open counts", () => {
  assert.deepStrictEqual(versions(mark({ version: 3 }), mark({ version: 1 })), []);
  assert.deepStrictEqual(versions(mark({ version: 3 }), mark({ done: false }), mark({ version: 1 })), [3, 2]);
});

const tree = [
  { names: ["a"], needs: [] },
  { names: ["b"], needs: ["a"] },
  { names: ["c"], needs: ["a"] },
  { names: ["d"], needs: ["c", "b"] },
  { names: ["e"], needs: ["d"] },
];
const way = (name, ...done) => missing(tree, name, (one) => done.includes(one)).map((one) => one.names[0]);

test("the missing blocks come in the order of the tree", () => {
  assert.deepStrictEqual(way("e"), ["a", "b", "c", "d"]);
  assert.deepStrictEqual(way("e", "a", "b"), ["c", "d"]);
  // A done block needs nothing before it.
  assert.deepStrictEqual(way("e", "d"), []);
  assert.deepStrictEqual(way("a"), []);
});

test("the way back and forward goes through other blocks", () => {
  assert.deepStrictEqual([...reach(tree, "d", false)].sort(), ["a", "b", "c"]);
  assert.deepStrictEqual([...reach(tree, "b", true)].sort(), ["d", "e"]);
});

const box = () => {
  const items = {};
  return {
    getItem: (key) => items[key] ?? null,
    setItem: (key, value) => {
      items[key] = value;
    },
    removeItem: (key) => delete items[key],
  };
};

test("a done mark keeps the version; one without it, and an unknown key, still import", () => {
  const store = progress.createStore(box());
  store.mark("c/one", [], true, 2);
  store.mark("c/two", [], true);
  store.mark("c/one", [], false, 2);
  const [done, open] = store.blocks().filter((event) => event.block === "c/one");
  assert.strictEqual(done.version, 2);
  assert.ok(!("version" in open));
  assert.ok(!("version" in store.blocks().find((event) => event.block === "c/two")));
  const other = progress.createStore(box());
  assert.strictEqual(other.importText(store.exportText()).added, 3);
  assert.strictEqual(other.exportText(), store.exportText());
  // A wrong version costs no mark.
  const strange = { ...mark({ version: "x" }), id: "s", at: "2026-12-01T10:00:00Z" };
  other.importText(JSON.stringify({ format: "course-progress/2", events: [strange] }));
  assert.strictEqual(other.state().aside, 0);
});
