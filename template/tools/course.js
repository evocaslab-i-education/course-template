// Block marks, the chosen path, the list of contents and the copy button of the course site. Nothing is sent
// from here: see course_progress.js. Every page works without this file; the controls it needs are hidden until it runs.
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
    if (found && found.dataset.lang !== document.documentElement.lang) {
      // A learning system opened the start page: the page in this language connects to it.
      const there = window.courseProgress.carry(found.href);
      if (there) location.replace(there);
    }
  }

  // The answer log of course_progress.js: one for every course of this address, so a shared block done in one
  // course is done in all.
  const progress = window.courseProgress;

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
  window.courseMarks = { read, write, wasOf };

  // The path chosen on the first page, kept by this browser. Several courses may share one address.
  const PATH = `${document.body.dataset.course}/path`;
  window.coursePath = {
    get: () => {
      try {
        return localStorage.getItem(PATH);
      } catch {
        return null;
      }
    },
    set: (path) => {
      try {
        localStorage.setItem(PATH, path);
      } catch {
        // No storage: the choice holds for this page.
      }
    },
  };
  const steps = [...document.querySelectorAll(".lesson [data-path]")];
  const chosen = window.coursePath.get();
  if (steps.some((step) => step.dataset.path === chosen)) {
    for (const step of steps) step.hidden = step.dataset.path !== chosen;
  }

  const contents = document.querySelector(".contents");
  if (contents) {
    // Beside the text on a wide screen, a closed line above it on a narrow one.
    const wide = matchMedia("(min-width: 72rem)");
    const fit = () => {
      contents.open = wide.matches;
    };
    wide.addEventListener("change", fit);
    fit();
    const links = [...contents.querySelectorAll("a")];
    const parts = links.map((link) => document.getElementById(decodeURIComponent(link.hash.slice(1))));
    // The part that is read now: the last one whose heading has passed the upper third of the window.
    const follow = () => {
      const at = parts.findLastIndex((part) => part.getBoundingClientRect().top < innerHeight / 3);
      links.forEach((link, i) => link.toggleAttribute("data-now", i === at));
    };
    const watch = new IntersectionObserver(follow, { rootMargin: "0px 0px -66%" });
    for (const part of parts) watch.observe(part);
    contents.addEventListener("click", (event) => {
      if (!wide.matches && event.target.closest("a")) contents.open = false;
    });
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
