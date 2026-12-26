// The quiz of a block page, its warm-up, or the questions due today: one at a time. Without this file a block
// page is a list with closed answers.
// Every text comes from the list that the build wrote; nothing is put into the page as HTML.
"use strict";

(() => {
  // FNV-1a over the UTF-8 bytes: the seed and a name give each list its own order.
  const hash = (text) => {
    let value = 0x811c9dc5;
    for (const byte of new TextEncoder().encode(text)) value = Math.imul(value ^ byte, 0x01000193);
    return value >>> 0;
  };

  // mulberry32: a small generator that gives the same numbers everywhere.
  const generator = (seed) => () => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), seed | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };

  // Which entry stands at each place (Fisher-Yates); a pinned entry keeps its place.
  const order = (seed, name, pinned) => {
    const number = generator(hash(`${seed}:${name}`));
    const free = pinned.map((_, at) => at).filter((at) => !pinned[at]);
    for (let i = free.length - 1; i > 0; i -= 1) {
      const j = Math.floor(number() * (i + 1));
      [free[i], free[j]] = [free[j], free[i]];
    }
    let next = 0;
    return pinned.map((fixed, at) => (fixed ? at : free[next++]));
  };

  // The entry at `at` comes once more in this run, after at least three others, or at the end with fewer left.
  // Wrong on that second try, it waits for tomorrow: the run always ends.
  const repeat = (turns, at) => {
    // A splice past the end appends.
    if (turns.indexOf(turns[at]) === at) turns.splice(at + 4, 0, turns[at]);
  };

  if (typeof module !== "undefined") module.exports = { order, repeat };
  if (typeof document === "undefined") return;

  // One form for one list: the warm-up of a later block, and the quiz of the block or the questions of today.
  const start = (section) => {
    const say = section.dataset;
    const list = section.querySelector(".questions");
    const all = [...list.children];

    const element = (name, text = "", attributes = {}) => {
      const made = document.createElement(name);
      made.textContent = text;
      for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, value);
      return made;
    };
    const copies = (node) => [...node.childNodes].map((child) => child.cloneNode(true));
    const filled = (text, values) => text.replace(/\{(\w+)\}/g, (all, key) => values[key] ?? all);

    // The page of what is due has `data-due`; there every question names its block.
    const due = "due" in say;
    const keyOf = (question) => question.dataset.quiz ?? say.quiz;
    const described = all.map((node) => {
      const keys = [keyOf(node), ...(node.dataset.was ?? say.was ?? "").split(" ").filter(Boolean)];
      const id = node.dataset.id;
      const open = node.dataset.type === "open";
      return { node, open, block: keys[0], q: `${keys[0]}#${id}`, names: keys.map((key) => `${key}#${id}`), rev: Number(node.dataset.rev) };
    });
    const schedule = window.courseSchedule;
    const history = () => window.courseProgress?.history() ?? [];
    const today = () => window.courseProgress?.today();
    // The warm-up (`data-pick`) asks a few questions of an earlier block: those the schedule names, and without
    // a day to count from the ones that the build left in sight.
    const warm = "pick" in say;
    const chosen = () =>
      schedule && today()
        ? schedule.warm(described, history(), today(), Number(say.pick)).map((one) => one.node)
        : all.filter((node) => !node.hidden);
    let questions = warm ? chosen() : all;
    const standing = element("div", "", { class: "standing" });
    list.before(standing);

    // How many questions a day; kept only for this choice.
    const LIMIT = `${document.body.dataset.course}/due-limit`;
    const limit = () => {
      try {
        // The second one is its name from before several courses shared an address.
        return Number(localStorage.getItem(LIMIT) ?? localStorage.getItem("course-due-limit")) || 20;
      } catch {
        return 20;
      }
    };

    const tell = (waiting) => {
      const lines = [];
      if (due) {
        if (waiting) lines.push(filled(say.waiting, { count: waiting }));
        const courses = schedule.others(described, history(), say.courses.split(" "), today(), say.blocks.split(" "));
        for (const course of courses) lines.push(filled(say.other, { course }));
      } else if (!warm && schedule && today()) {
        const found = schedule.standing(described, history(), today());
        if (found.learned) lines.push(found.review ? say.review : say.learned);
      }
      standing.replaceChildren(...lines.map((line) => element("p", line)));
    };

    // What the learner added to today's limit by going on.
    let extra = 0;
    const planned = () => schedule.plan(described, history(), today(), limit() + extra);

    // Today's share is done and more wait: say so, and offer to go on.
    const pause = ({ done, waiting }) => {
      const line = element("p", filled(say.done, { done, count: waiting }), { tabindex: "-1" });
      const more = element("button", say.more, { type: "button", class: "ui-chip" });
      more.addEventListener("click", () => {
        // The limit counts what is done today, also what was done before a reload.
        extra = done;
        run().focus();
      });
      return [line, more];
    };

    const place = (node) => {
      const old = section.querySelector(".run");
      if (old) old.replaceWith(node);
      else list.before(node);
    };

    // The names of this block in the log, for its done mark.
    const was = (say.was ?? "").split(" ").filter(Boolean);
    // The learner said "I know this": every answer right at the first try marks the block done, as its box does.
    const prove = (passed) => {
      if (passed) {
        window.courseProgress?.mark(say.quiz, was, true);
        document.dispatchEvent(new Event("course-marked"));
      }
      return element("p", passed ? say.proved : say.unproved, { class: "verdict" });
    };

    const run = (proving = false) => {
      const seed = crypto.getRandomValues(new Uint32Array(1))[0];
      const keep = "fixed" in say;
      let turns;
      let waiting = 0;
      let plan;
      if (due) {
        plan = planned();
        turns = plan.turns.map((one) => one.node);
        waiting = plan.waiting;
      } else {
        turns = order(seed, "", questions.map(() => keep)).map((at) => questions[at]);
      }
      // Only the first try of a question counts in the score.
      const tried = new Set();
      let right = 0;
      let at = 0;
      if (!turns.length) {
        tell(0);
        if (!waiting) {
          const none = element("p", say.nothing, { class: "run", tabindex: "-1" });
          place(none);
          return none;
        }
        const box = element("div", "", { class: "run ui-card" });
        box.append(...pause(plan));
        place(box);
        return box.firstChild;
      }
      tell(waiting);

      const summary = () => {
        window.courseProgress?.finished();
        const score = element("p", filled(say.score, { right, all: tried.size }), { tabindex: "-1" });
        const again = element("button", say.again, { type: "button", class: "ui-chip" });
        again.addEventListener("click", () => run().focus());
        const box = element("div", "", { class: "run ui-card" });
        box.append(score, ...(proving ? [prove(right === tried.size)] : []), again);
        // The quiz of a block page: the learner still marks the block, further down.
        const mark = section.id === "quiz" && !due ? document.getElementById("mark-done") : null;
        if (mark && window.courseProgress && !window.courseProgress.marks()([say.quiz, ...was])) {
          const way = element("p");
          way.append(element("a", say.finish_block, { href: "#mark-done" }));
          box.append(way);
        }
        const rest = due ? planned() : null;
        if (rest && !rest.turns.length && rest.waiting) box.append(...pause(rest));
        const offer = window.courseProgress?.offer();
        if (offer) box.append(offer);
        place(box);
        tell(0);
        score.focus();
      };

      // The type `choice`, also the line to pick. The other types are in course_kinds.js, with the same shape.
      const choice = (question) => {
        const choices = [...question.querySelector(".choices").children];
        const answers = new Map([...question.querySelector(".answers").children].map((li) => [li.dataset.id, li]));
        const correct = new Set([...answers.values()].filter((li) => "correct" in li.dataset).map((li) => li.dataset.id));
        const fixed = keep || "fixed" in question.dataset;
        const id = question.dataset.id;
        const shown = order(seed, id, choices.map((one) => fixed || "pin" in one.dataset)).map((i) => choices[i]);
        const many = correct.size > 1;
        const nodes = [element("p", many ? say.many : say.one)];
        for (const one of shown) {
          const label = element("label", "", { class: "choice" });
          const input = element("input", "", { type: many ? "checkbox" : "radio", name: "choice" });
          input.value = one.dataset.id;
          const text = element("span");
          text.append(...copies(one));
          label.append(input, text);
          nodes.push(label);
        }
        const read = () => {
          const picked = nodes.flatMap((node) => [...node.querySelectorAll("input:checked")]).map((input) => input.value);
          if (!picked.length) return null;
          const good = picked.length === correct.size && picked.every((pick) => correct.has(pick));
          // The chosen answer's explanation first, then the correct one, then the others.
          const ids = shown.map((one) => one.dataset.id);
          const sorted = [
            ...ids.filter((one) => picked.includes(one)),
            ...ids.filter((one) => !picked.includes(one) && correct.has(one)),
            ...ids.filter((one) => !picked.includes(one) && !correct.has(one)),
          ];
          const why = element("ul", "", { class: "answers" });
          for (const one of sorted) {
            const item = element("li", "", { class: correct.has(one) ? "right" : "wrong" });
            if (picked.includes(one)) item.append(element("p", say.yours, { class: "yours" }));
            item.append(...copies(answers.get(one)));
            why.append(item);
          }
          return { why, result: good ? "right" : "wrong", pick: ids.filter((one) => picked.includes(one)) };
        };
        return { nodes, label: say.check, read };
      };

      const show = () => {
        const question = turns[at];
        const kind = question.dataset.type;
        const tools = { say, element, copies, filled, order, seed };
        const built = kind ? window.courseKinds[kind](question, tools) : choice(question);

        const form = element("form", "", { class: "run ui-card" });
        const fields = element("fieldset");
        const legend = element("legend", filled(say.number, { number: at + 1, all: turns.length }), { tabindex: "-1" });
        const ask = element("div", "", { id: `ask-${section.id}` });
        ask.append(...copies(question.querySelector(".ask")));
        fields.setAttribute("aria-describedby", `ask-${section.id}`);
        fields.append(legend, ask, ...built.nodes);
        const check = element("button", built.label, { type: "submit", class: "ui-chip" });
        const result = element("p", "", { role: "status", class: "result", tabindex: "-1" });
        form.append(fields, check, result);
        if (proving) form.prepend(element("p", say.proving));

        // The answer is judged: count it, keep it and offer the next one.
        const finish = (verdict, pick, text) => {
          const good = verdict === "right";
          if (good && !tried.has(question)) right += 1;
          tried.add(question);
          // A wrong one comes again in this run, after at least three other questions.
          if (verdict === "wrong") repeat(turns, at);
          result.textContent = text;
          form.dataset.result = verdict;
          const last = at + 1 === turns.length;
          const next = element("button", last ? say.finish : say.next, { type: "button", class: "ui-chip" });
          next.addEventListener("click", () => {
            at += 1;
            if (at === turns.length) summary();
            else show().focus();
          });
          form.append(next);
          result.focus();
          window.courseProgress?.add({
            type: "answer",
            q: `${keyOf(question)}#${question.dataset.id}`,
            rev: Number(question.dataset.rev),
            result: verdict,
            seed,
            ...(pick ? { pick } : {}),
          });
        };

        form.addEventListener("submit", (event) => {
          event.preventDefault();
          if (check.hidden) return;
          const got = built.read();
          if (!got) {
            result.textContent = built.missing ?? say.none;
            return;
          }
          for (const input of fields.querySelectorAll("input, button")) input.disabled = true;
          check.hidden = true;
          if (got.result) {
            form.append(got.why);
            finish(got.result, got.pick, got.result === "right" ? say.correct : say.wrong);
            return;
          }
          // The learner rates an answer that nothing can check.
          const rate = got.rate((verdict, name) => {
            rate.remove();
            finish(verdict, undefined, name);
          });
          result.textContent = say.rate;
          form.append(got.why, rate);
          result.focus();
          // Only `course.py serve` has a tutor.
          window.courseTutor?.offer(form, `${keyOf(question)}#${question.dataset.id}`);
        });

        place(form);
        return legend;
      };

      return show();
    };

    if (due && !(schedule && today())) return;
    if (due) {
      const select = element("select");
      for (const count of [10, 20, 40]) select.append(element("option", String(count), { value: count }));
      select.value = String(limit());
      select.addEventListener("change", () => {
        try {
          localStorage.setItem(LIMIT, select.value);
        } catch {
          // Storage is turned off: the box of the progress says so.
        }
        extra = 0;
        run();
      });
      const label = element("label", `${say.limit} `, { class: "limit" });
      label.append(select);
      section.append(label);
    }
    run();
    list.hidden = true;
    // "I know this" stands at the top of a block page while the block is not done.
    const know = section.id === "quiz" && !due ? document.getElementById("know") : null;
    if (know) {
      const offer = () => {
        know.hidden = !window.courseProgress || window.courseProgress.marks()([say.quiz, ...was]);
      };
      know.querySelector("button").addEventListener("click", () => run(true).focus());
      // `change`: the box at the end of the page.
      for (const event of ["change", "course-marked", "course-progress"]) document.addEventListener(event, offer);
      for (const event of ["pageshow", "storage"]) window.addEventListener(event, offer);
      offer();
    }
    // An import or a clear changes what is known.
    document.addEventListener("course-progress", () => {
      if (warm) questions = chosen();
      if (due || warm) run();
      else tell(0);
    });
  };

  for (const id of ["warm-up", "quiz"]) {
    const section = document.getElementById(id);
    if (section) start(section);
  }
})();
