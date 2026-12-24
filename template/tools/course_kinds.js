// The question types `output`, `order` and `open`; a page without them does not load this file.
// What the learner types stays in the page: it is compared or looked at, never stored, sent or put in as HTML.
"use strict";

(() => {
  // As in course_quiz.py: the kind of line end, spaces at the end of a line and empty lines at the end are
  // ignored; an accent typed apart from its letter and a non-breaking space count as their usual form.
  const clean = (text) =>
    text.normalize("NFC").replace(/\u00a0/g, " ").replace(/\r\n?/g, "\n").split("\n")
      .map((line) => line.replace(/[ \t]+$/, "")).join("\n").replace(/\n+$/, "");
  const same = (typed, expected) => clean(typed) === clean(expected);

  // The mixed start of the lines `shown`: shuffled again while those that belong already stand in the `right`
  // order. `order` is the shuffle of course_quiz.js. Lines that are all the same cannot be mixed.
  const mix = (order, seed, name, shown, right) => {
    let at = [];
    for (let again = 0; again < 100; again += 1) {
      at = order(seed + again, name, shown.map(() => false));
      const kept = at.map((i) => shown[i]).filter((line) => right.includes(line));
      if (kept.length !== right.length || kept.some((line, i) => line !== right[i])) break;
    }
    return at;
  };

  if (typeof module !== "undefined") module.exports = { same, mix };
  if (typeof window === "undefined") return;

  // Each type returns {nodes, label, missing, read}. `read` gives null while there is no answer, else
  // {why, result}; without a result it gives `rate`, the buttons with which the learner judges the answer.
  const field = (tools, text, rows) => {
    const label = tools.element("label", text, { class: "typed" });
    const area = tools.element("textarea", "", {
      rows,
      autocomplete: "off",
      autocapitalize: "off",
      spellcheck: "false",
    });
    label.append(area);
    return { label, area };
  };

  const output = (question, tools) => {
    const { say, element, copies } = tools;
    const { label, area } = field(tools, say.typed, 4);
    const rules = element("p", "", { class: "rules" });
    rules.append(...copies(question.querySelector(".ask .rules")));
    return {
      nodes: [label],
      label: say.check,
      missing: say.first,
      read() {
        if (!area.value.trim()) return null;
        const found = [...question.querySelector(".answers").children];
        const text = (item) => item.querySelector("code").textContent;
        const mine = found.find((item) => same(area.value, text(item)));
        // The one that was typed first, then the right one, then the other traps.
        const rank = (item) => (item === mine ? 0 : item.classList.contains("expected") ? 1 : 2);
        const why = element("ul", "", { class: "answers" });
        for (const item of [...found].sort((a, b) => rank(a) - rank(b))) {
          const copy = element("li");
          if (item === mine) copy.append(element("p", say.yours, { class: "yours" }));
          copy.append(...copies(item));
          why.append(copy);
        }
        area.readOnly = true;
        return { why, result: mine?.classList.contains("expected") ? "right" : "wrong" };
      },
    };
  };

  const order = (question, tools) => {
    const { say, element, copies, filled, seed } = tools;
    const pool = [...question.querySelector(".pool").children];
    const extra = question.querySelector(".extra") !== null;
    const list = element("ol", "", { class: "lines" });
    const moved = element("p", "", { role: "status", class: "moved" });
    const move = (item, button, step) => {
      const other = step < 0 ? item.previousElementSibling : item.nextElementSibling;
      if (!other) return;
      // The other one moves, so that the focus stays on the button.
      if (step < 0) item.after(other);
      else item.before(other);
      button.focus();
      const place = [...list.children].indexOf(item) + 1;
      moved.textContent = filled(say.moved, { place, all: pool.length });
    };
    const text = (node) => node.querySelector("code").textContent;
    const right = [...question.querySelectorAll(".right code")].map((code) => code.textContent);
    for (const at of mix(tools.order, seed, question.dataset.id, pool.map(text), right)) {
      const item = element("li");
      const line = element("span");
      line.append(...copies(pool[at]));
      item.append(line);
      for (const [name, step] of [[say.up, -1], [say.down, 1]]) {
        const label = `${name}: ${line.textContent.trim()}`;
        const button = element("button", name, { type: "button", class: "ui-chip", "aria-label": label });
        button.addEventListener("click", () => move(item, button, step));
        item.append(button);
      }
      if (extra) {
        const label = element("label", "", { class: "unused" });
        const name = `${say.unused}: ${line.textContent.trim()}`;
        label.append(element("input", "", { type: "checkbox", "aria-label": name }), ` ${say.unused}`);
        item.append(label);
      }
      list.append(item);
    }
    return {
      nodes: [list, moved],
      label: say.check,
      read() {
        const mine = [...list.children]
          .filter((item) => !item.querySelector("input")?.checked)
          .map((item) => item.querySelector("code").textContent);
        const good = mine.length === right.length && mine.every((line, at) => line === right[at]);
        const why = element("div", "", { class: "answers" });
        why.append(...copies(question.querySelector(".answers")));
        return { why, result: good ? "right" : "wrong" };
      },
    };
  };

  const open = (question, tools) => {
    const { say, element, copies } = tools;
    const { label, area } = field(tools, say.write, 5);
    return {
      nodes: [label],
      label: say.show,
      missing: say.first,
      read() {
        if (!area.value.trim()) return null;
        const why = element("div", "", { class: "answers" });
        why.append(...copies(question.querySelector(".answers")));
        // What was typed stays readable beside the model answer.
        area.readOnly = true;
        const rate = (done) => {
          const group = element("div", "", { class: "rate", role: "group", "aria-label": say.rate });
          for (const [verdict, name] of [["right", say.good], ["partly", say.partly], ["wrong", say.bad]]) {
            const button = element("button", name, { type: "button", class: "ui-chip" });
            button.addEventListener("click", () => done(verdict, name));
            group.append(button);
          }
          return group;
        };
        return { why, rate };
      },
    };
  };

  window.courseKinds = { output, order, open };
})();
