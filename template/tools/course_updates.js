// What changed in a block since the learner finished it, and the way to a block: from the learner's log and the list
// of blocks that the build wrote (blocks.<lang>.js). A done mark is only read here, never taken away.
"use strict";

(() => {
  // A mark of the first log version has no day: nobody knows which version it saw.
  const UNKNOWN_DAY = "1970-01-01";
  const isVersion = (value) => Number.isInteger(value) && value >= 1;

  // The version that a done mark stands for: its own, else the one of its day; null when nobody knows.
  const versionOf = (event, changes) => {
    if (isVersion(event.version)) return event.version;
    if (event.day === UNKNOWN_DAY) return null;
    return Math.max(1, ...changes.filter((change) => change.date <= event.day).map((change) => change.version));
  };

  // The changes that a learner who finished the block has not seen; `marks` are the block events in the order of time.
  const unseen = (block, marks) => {
    const own = marks.filter((event) => block.names.includes(event.block));
    const since = own.slice(own.findLastIndex((event) => !event.done) + 1);
    if (!since.length) return [];
    const seen = since.map((event) => versionOf(event, block.changes));
    if (seen.every((version) => version === null)) return [];
    const last = Math.max(...seen.filter((version) => version !== null));
    return block.changes.filter((change) => change.version > last);
  };

  // What is still to do before a block, in the order of the tree. A done block needs nothing before it.
  const missing = (blocks, name, isDone) => {
    const found = new Set();
    const visit = (block) => {
      for (const need of blocks.find((one) => one.names[0] === block)?.needs ?? []) {
        if (found.has(need) || isDone(need)) continue;
        found.add(need);
        visit(need);
      }
    };
    visit(name);
    return blocks.filter((block) => found.has(block.names[0]));
  };

  // Every block that this one needs, or that needs it, also through others.
  const reach = (blocks, name, forward) => {
    const found = new Set();
    const visit = (from) => {
      const next = forward
        ? blocks.filter((one) => one.needs.includes(from)).map((one) => one.names[0])
        : (blocks.find((one) => one.names[0] === from)?.needs ?? []);
      for (const one of next) {
        if (found.has(one)) continue;
        found.add(one);
        visit(one);
      }
    };
    visit(name);
    return found;
  };

  if (typeof module !== "undefined") module.exports = { unseen, missing, reach };
  if (typeof document === "undefined") return;

  const blocks = window.courseBlocks ?? [];
  const progress = window.courseProgress;
  const find = (name) => blocks.find((block) => block.names[0] === name) ?? blocks.find((block) => block.names.includes(name));

  // The state of the blocks now: read once per drawing of a page.
  const now = () => {
    const done = progress.marks();
    const isDone = (name) => done(find(name)?.names ?? [name]);
    const stateOf = (name) => {
      if (isDone(name)) return "done";
      return (find(name)?.needs ?? []).every(isDone) ? "available" : "locked";
    };
    return { isDone, stateOf, missing: (name) => missing(blocks, name, isDone) };
  };

  const listeners = [];
  window.courseUpdates = {
    MARKS: { done: "✓", available: "○", locked: "◇" },
    find,
    now,
    needs: (name) => reach(blocks, name, false),
    opens: (name) => reach(blocks, name, true),
    version: (name) => find(name)?.version,
    // Call now and after every change of the log, also from another tab or with the back button.
    follow(show) {
      listeners.push(show);
      show();
    },
  };

  const showUpdates = () => {
    const marks = progress.blocks();
    const changed = new Map(blocks.map((block) => [block, unseen(block, marks).map((change) => change.version)]));
    for (const badge of document.querySelectorAll(".updated")) {
      const item = badge.closest("[data-block]");
      const versions = changed.get(find(item.dataset.block)) ?? [];
      const own = item.dataset.version;
      badge.hidden = own ? !versions.includes(Number(own)) : !versions.length;
    }
    const line = document.getElementById("updated-count");
    if (line) {
      const count = [...changed.values()].filter((versions) => versions.length).length;
      line.textContent = line.dataset.count.replace("{count}", String(count));
      line.hidden = !count;
    }
    const box = document.getElementById("updated");
    if (box) {
      const versions = changed.get(find(document.getElementById("mark-done").dataset.block)) ?? [];
      for (const item of box.querySelectorAll("[data-version]")) item.hidden = !versions.includes(Number(item.dataset.version));
      box.hidden = !versions.length;
    }
  };

  const showAll = () => {
    for (const show of listeners) show();
  };
  document.querySelector("#updated button")?.addEventListener("click", () => {
    const { block, was = "" } = document.getElementById("mark-done").dataset;
    // Done once more, now with this version.
    progress.mark(block, was.split(" ").filter(Boolean), true);
    showAll();
    // The box is gone: the focus goes to the text.
    const title = document.querySelector("h1");
    title.tabIndex = -1;
    title.focus({ preventScroll: true });
  });
  window.courseUpdates.follow(showUpdates);
  // The box "done" of a block or of the tree: its own script has written the mark when the event comes here.
  document.addEventListener("change", (event) => {
    if (event.target.matches("#mark-done input, li[data-block] input")) showAll();
  });
  for (const event of ["course-progress", "course-marked"]) document.addEventListener(event, showAll);
  for (const event of ["pageshow", "storage"]) window.addEventListener(event, showAll);
})();
