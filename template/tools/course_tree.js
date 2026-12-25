// The page of the technology tree: the state of each block, where to start, and the marks of the learner.
"use strict";

(() => {
  const { read, write } = window.courseMarks;
  const MARKS = { done: "✓", available: "○", locked: "◇" };

  const stateOf = (block, needs, saved) => {
    if (saved[block] === "done") return "done";
    return needs.every((need) => saved[need] === "done") ? "available" : "locked";
  };

  const showTree = (tree) => {
    const saved = read();
    const items = [...tree.querySelectorAll("li[data-block]")];
    const done = { core: 0, extra: 0 };
    for (const item of items) {
      const block = item.dataset.block;
      const state = stateOf(block, item.dataset.needs.split(" ").filter(Boolean), saved);
      if (state === "done") done["optional" in item.dataset ? "extra" : "core"] += 1;
      item.dataset.state = state;
      const text = item.querySelector(".state");
      text.textContent = `${MARKS[state]} ${tree.dataset[state]}`;
      text.hidden = false;
      item.querySelector("label").hidden = false;
      item.querySelector("input").checked = state === "done";
      for (const box of document.querySelectorAll(".box")) {
        if (box.dataset.block !== block) continue;
        box.dataset.state = state;
        box.querySelector(".mark").textContent = MARKS[state];
      }
    }
    // Start here: the first core block to do, else any block to do; with nothing left, no line.
    const open = items.filter((item) => item.dataset.state === "available");
    const next = open.find((item) => !("optional" in item.dataset)) ?? open[0];
    tree.dataset.next = next?.dataset.block ?? "";
    const start = document.getElementById("start");
    if (start) {
      start.hidden = !next;
      if (next) {
        const title = next.querySelector(".title");
        const link = start.querySelector("a");
        link.href = title.getAttribute("href");
        link.textContent = title.textContent;
      }
    }
    document.getElementById("count").textContent = tree.dataset.count
      .replace("{done}", String(done.core))
      .replace("{all}", String(items.length))
      .replace("{core}", String(done.core))
      .replace("{cores}", String(items.filter((item) => !("optional" in item.dataset)).length))
      .replace("{extra}", String(done.extra));
  };

  const tree = document.getElementById("tree");
  tree.addEventListener("change", (event) => {
    const item = event.target.closest("li[data-block]");
    if (!item) return;
    write(item, event.target.checked);
    showTree(tree);
  });
  const reset = document.getElementById("reset");
  reset.hidden = false;
  reset.addEventListener("click", () => {
    if (!window.confirm(tree.dataset.sure)) return;
    window.courseProgress.clear();
    showTree(tree);
  });
  // Another tab, or a return to this page with the back button.
  window.addEventListener("storage", () => showTree(tree));
  document.addEventListener("course-progress", () => showTree(tree));
  window.addEventListener("pageshow", () => showTree(tree));
  for (const [state, sign] of Object.entries(MARKS)) document.querySelector(`.sign-${state}`).textContent = sign;
  document.querySelector(".legend").hidden = false;
  showTree(tree);
  // A narrow screen shows a part of the drawing: open it at the block that "start here" names.
  const drawing = document.querySelector(".drawing");
  const next = [...drawing.querySelectorAll(".box")]
    .find((box) => box.dataset.block === tree.dataset.next)
    ?.getBoundingClientRect();
  const frame = drawing.getBoundingClientRect();
  if (next) drawing.scrollLeft = next.left + next.width / 2 - frame.left - frame.width / 2;
})();
