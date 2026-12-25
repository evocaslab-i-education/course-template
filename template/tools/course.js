// Block marks and the copy button of the course site. Nothing is sent: see course_progress.js.
// Every page works without this file; the controls it needs are hidden until it runs.
"use strict";

(() => {
  // The start page opens in the language chosen on the switch, else in the first one of the browser that we have.
  if ("start" in document.documentElement.dataset) {
    const links = [...document.querySelectorAll("[data-ui-lang] a")];
    const wanted = [...navigator.languages];
    try {
      wanted.unshift(localStorage.getItem("ui-lang") ?? "");
    } catch {
      // No storage: the languages of the browser decide.
    }
    const codes = wanted.map((lang) => lang.toLowerCase().split("-")[0]);
    const found = codes.map((code) => links.find((link) => link.dataset.lang === code)).find(Boolean);
    if (found && found.dataset.lang !== document.documentElement.lang) location.replace(found.href);
  }

  // The answer log of course_progress.js: one for every course of this address, so a shared block done in one
  // course is done in all.
  const progress = window.courseProgress;
  const MARKS = { done: "✓", available: "○", locked: "◇" };

  // A block that was renamed: a mark under an old name counts for the new one.
  const wasOf = (item) => (item.dataset.was ?? "").split(" ").filter(Boolean);
  const read = () => {
    const done = progress.marks();
    const saved = {};
    for (const item of document.querySelectorAll("li[data-block], #mark-done")) {
      if (done([item.dataset.block, ...wasOf(item)])) saved[item.dataset.block] = "done";
    }
    return saved;
  };

  const write = (item, done) => progress.mark(item.dataset.block, wasOf(item), done);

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
  if (tree) {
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
      progress.clear();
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
  }

  const mark = document.getElementById("mark-done");
  if (mark) {
    const box = mark.querySelector("input");
    const show = () => {
      box.checked = read()[mark.dataset.block] === "done";
    };
    show();
    mark.hidden = false;
    box.addEventListener("change", () => {
      write(mark, box.checked);
      show();
    });
    window.addEventListener("pageshow", show);
    document.addEventListener("course-progress", show);
    // The quiz marked the block (course_quiz.js).
    document.addEventListener("course-marked", show);
  }

  const copy = document.getElementById("copy-pack");
  // A page opened from disk may not read the pack file: the download link stays.
  if (copy && location.protocol !== "file:") {
    const status = document.getElementById("copy-status");
    copy.hidden = false;
    copy.addEventListener("click", async () => {
      try {
        const answer = await fetch(copy.dataset.pack);
        if (!answer.ok) throw new Error(String(answer.status));
        await navigator.clipboard.writeText(await answer.text());
        status.textContent = copy.dataset.copied;
      } catch {
        status.textContent = copy.dataset.failed;
      }
    });
  }
})();
