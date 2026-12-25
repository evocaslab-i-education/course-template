// The explainer of a block page: the steps of a program, one at a time. Without this file every step
// stands on the page, one under another. Nothing plays by itself.
// Every text comes from the page that the build wrote; nothing is put into the page as HTML.
"use strict";

(() => {
  const section = document.getElementById("steps");
  if (!section) return;
  const say = section.dataset;
  const element = (name, text = "", attributes = {}) => {
    const made = document.createElement(name);
    made.textContent = text;
    for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, value);
    return made;
  };
  const filled = (text, values) => text.replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);
  const copies = (node) => [...node.childNodes].map((child) => child.cloneNode(true));
  // The text of a node with a space between its parts.
  const read = (node) => node.textContent.replace(/\s+/g, " ").trim();

  const cases = [...section.querySelectorAll(":scope > .case")].map((node) => ({
    node,
    name: node.querySelector("h3"),
    steps: [...node.querySelectorAll(":scope > .steps > li")],
  }));
  // The steps whose question was answered: it is not asked twice.
  const answered = new Set();
  let chosen = 0;
  let at = 0;

  const controls = element("div", "", { class: "controls" });
  const back = element("button", say.back, { type: "button", class: "ui-chip back" });
  const next = element("button", say.next, { type: "button", class: "ui-chip next" });
  const slider = element("input", "", { type: "range", min: "1", step: "1", "aria-label": say.step });
  const position = element("p", "", { class: "position" });
  controls.append(back, slider, next, position);
  const question = element("div", "", { class: "question" });
  const status = element("p", "", { class: "only-read", role: "status" });

  // What the figure of a step says, for a person who does not see it.
  const spoken = (step) => {
    const parts = [read(step.querySelector("figcaption"))];
    for (const column of step.querySelectorAll(".boxes > div")) {
      const found = [...column.querySelectorAll("li, .none")].map(read);
      parts.push(`${read(column.firstElementChild)}: ${found.join("; ")}.`);
    }
    const error = step.querySelector(".error");
    if (error) parts.push(`${read(error.firstElementChild)} ${error.querySelector("code").textContent.split("\n")[0]}`);
    return parts.join(" ");
  };

  const asks = (step) => step.querySelector(".predict") !== null && !answered.has(step);

  const ask = (step) => {
    const form = element("form", "", { class: "run ui-card" });
    const fields = element("fieldset");
    fields.append(element("legend", say.ask));
    const options = [...step.querySelectorAll(".predict li")];
    for (const option of options) {
      const label = element("label", "", { class: "choice" });
      const input = element("input", "", { type: "radio", name: "steps-answer" });
      const text = element("span");
      text.append(...copies(option));
      label.append(input, text);
      fields.append(label);
    }
    const button = element("button", say.show, { type: "submit", class: "ui-chip" });
    const missing = element("p", "", { role: "status" });
    form.append(fields, button, missing);
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const picked = [...fields.querySelectorAll("input")].findIndex((input) => input.checked);
      if (picked < 0) {
        missing.textContent = say.none;
        return;
      }
      answered.add(step);
      show(true);
      const right = options.find((option) => "correct" in option.dataset);
      const good = options[picked] === right;
      const verdict = element("p", good ? say.right : `${say.wrong} `, { class: "verdict", tabindex: "-1" });
      if (!good) verdict.append(...copies(right));
      question.replaceChildren(verdict);
      verdict.focus();
    });
    return form;
  };

  const show = (announce) => {
    const { steps } = cases[chosen];
    cases.forEach((one, number) => {
      one.node.hidden = number !== chosen;
      one.name.hidden = true;
    });
    steps.forEach((step, number) => {
      step.hidden = number !== at;
    });
    const step = steps[at];
    const asking = asks(step);
    // Before the answer only the code and its marked line are in sight.
    for (const part of step.querySelector("figure").children) part.hidden = asking && !part.matches(".code");
    question.replaceChildren(...(asking ? [ask(step)] : []));
    const where = filled(say.position, { number: at + 1, all: steps.length });
    position.textContent = where;
    slider.max = String(steps.length);
    slider.value = String(at + 1);
    slider.setAttribute("aria-valuetext", where);
    // Not `disabled`: a button that has the focus would lose it.
    back.setAttribute("aria-disabled", String(at === 0));
    next.setAttribute("aria-disabled", String(at === steps.length - 1));
    if (announce) status.textContent = asking ? `${where}. ${say.ask}` : spoken(step);
  };

  const go = (number) => {
    const to = Math.min(Math.max(number, 0), cases[chosen].steps.length - 1);
    if (to === at) return;
    at = to;
    show(true);
  };
  back.addEventListener("click", () => go(at - 1));
  next.addEventListener("click", () => go(at + 1));
  slider.addEventListener("input", () => go(Number(slider.value) - 1));

  const added = [];
  const prompt = section.querySelector(":scope > .choose");
  if (prompt) {
    const fields = element("fieldset", "", { class: "cases" });
    const legend = element("legend");
    legend.append(...copies(prompt));
    fields.append(legend);
    cases.forEach((one, number) => {
      const label = element("label", "", { class: "choice" });
      const input = element("input", "", { type: "radio", name: "steps-case" });
      input.checked = number === chosen;
      input.addEventListener("change", () => {
        chosen = number;
        at = 0;
        show(true);
      });
      const text = element("span");
      text.append(...copies(one.name));
      label.append(input, text);
      fields.append(label);
    });
    added.push(fields);
  }
  cases[0].node.before(...added, controls, question, status);
  section.classList.add("folded");
  show(false);
})();
