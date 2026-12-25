// The exercises of a block page: which ones passed, from the learner's log. A page of `course.py serve` also
// reads the results that `course.py check` wrote on this machine, so that nothing has to be imported.
(() => {
  "use strict";

  // The last result of every exercise, by its number. `names` are the names the block had.
  const states = (events, names) => {
    const found = new Map();
    for (const event of events) {
      if (event.type !== "exercise" || typeof event.q !== "string") continue;
      const [block, number] = event.q.split("#exercise-");
      if (names.includes(block)) found.set(number, event.result === "right" ? "right" : "wrong");
    }
    return found;
  };

  // The link that opens a file at a line, for an editor that has such links.
  const opener = (editor, root, file, line) => {
    const path = `${root.replaceAll("\\", "/").replace(/^(?!\/)/, "/")}/${file}`;
    return `${editor}://file${encodeURI(path).replaceAll("#", "%23").replaceAll("?", "%3F")}:${line}`;
  };

  if (typeof module !== "undefined") module.exports = { states, opener };
  if (typeof document === "undefined") return;

  const box = document.getElementById("exercises");
  const progress = window.courseProgress;
  if (!box || !progress) return;
  const say = box.dataset;
  const names = [say.block, ...(say.was ?? "").split(" ").filter(Boolean)];
  const rows = [...box.querySelectorAll("li[data-n]")];

  const show = () => {
    const found = states(progress.events(), names);
    for (const row of rows) {
      const state = found.get(row.dataset.n);
      const text = state === "right" ? say.passed : state === "wrong" ? say.failed : say.open;
      const place = row.querySelector(".state");
      if (place.textContent !== text) place.textContent = text;
    }
  };

  const editors = (root) => {
    for (const row of rows) {
      if (row.querySelector("a")) continue;
      for (const [editor, label] of [["vscode", say.vscode], ["zed", say.zed]]) {
        const link = document.createElement("a");
        link.href = opener(editor, root, row.dataset.file, row.dataset.line);
        link.textContent = label;
        row.append(" ", link);
      }
    }
  };

  const address = document.querySelector('meta[name="course-results"]')?.content;
  const read = async () => {
    try {
      const answer = await fetch(address, { cache: "no-store" });
      if (!answer.ok) return;
      const { root, events } = await answer.json();
      editors(root);
      // Only new events are saved and sent.
      const known = new Set(progress.events().map((event) => event.id));
      const fresh = events.filter((event) => !known.has(event.id));
      if (fresh.length) progress.absorb(fresh);
    } catch {
      // The server was stopped: the page keeps what it has.
    }
  };

  document.addEventListener("course-progress", show);
  window.addEventListener("storage", show);
  show();
  if (address) {
    // The learner comes back from the editor.
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) void read();
    });
    window.addEventListener("focus", () => void read());
    void read();
  }
})();
