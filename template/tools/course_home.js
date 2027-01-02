// The first page: the state of each block, the next one to open and what is due, from the learner's log.
"use strict";

(() => {
  // The exercises whose last check failed on an earlier day, the longest waiting first. A passed one does not come
  // back: its solution stays in the file, so there is nothing to do again. A block is {names}. It stands here and
  // not in course_schedule.js: a lesson page need not load it.
  const unfinished = (blocks, events, today) => {
    const last = new Map();
    const results = events.filter(
      (event) => event.type === "exercise" && typeof event.q === "string" && typeof event.day === "string",
    );
    // `events` come in the order of time.
    for (const event of results) {
      const [name, number] = event.q.split("#exercise-");
      const block = blocks.find((one) => one.names.includes(name));
      if (block && number) last.set(`${block.names[0]}#${number}`, { block, number, day: event.day, result: event.result });
    }
    return [...last.values()]
      .filter((one) => one.result !== "right" && one.day < today)
      .sort((a, b) => a.day.localeCompare(b.day));
  };

  // A block of a course that is not public yet has no page here: nothing to open.
  const withPage = (blocks) => blocks.filter((block) => block.url);

  if (typeof module !== "undefined") module.exports = { unfinished, withPage };
  if (typeof document === "undefined") return;

  const progress = window.courseProgress;
  const schedule = window.courseSchedule;
  const say = document.querySelector(".hero").dataset;
  const choices = [...document.querySelectorAll('.paths input[name="path"]')];
  const quizzes = window.courseQuizzed ?? [];

  const saved = choices.find((choice) => choice.value === window.coursePath.get());
  if (saved) saved.checked = true;

  const namesOf = (card) => [card.dataset.block, ...window.courseMarks.wasOf(card)];

  // A weak block says so also when it is done; one with an answer and no mark is in progress.
  const stateOf = (names, done, weak, begun) => {
    if (names.some((name) => weak.has(name))) return "weak";
    if (done(names)) return "done";
    return names.some((name) => begun.has(name)) ? "going" : "new";
  };

  const showToday = (events, weakest) => {
    const box = document.getElementById("today");
    const today = progress.today();
    if (!box || !today) return;
    const questions = quizzes.flatMap(({ names, questions: list }) =>
      list.map(([id, rev]) => ({ q: `${names[0]}#${id}`, names: names.map((name) => `${name}#${id}`), rev, block: names[0] })),
    );
    const { turns, waiting } = schedule.plan(questions, events, today, Infinity);
    const count = turns.length + waiting;
    const line = box.querySelector(".count");
    line.textContent = box.dataset.due.replace("{count}", String(count));
    line.hidden = box.querySelector(".review").hidden = !count;
    const look = box.querySelector(".look");
    look.hidden = !weakest.length;
    if (weakest.length) {
      const link = look.querySelector("a");
      link.href = weakest[0].block.url;
      link.textContent = weakest[0].block.title;
    }
    box.hidden = !count && !weakest.length;
  };

  // What can be opened now, the chosen path first, and the exercises that wait. Nothing begun: the button above says
  // enough, so the box stays away.
  const showNow = (cards, begun) => {
    const box = document.getElementById("now");
    const updates = window.courseUpdates;
    if (!box || !updates) return;
    const blocks = withPage(window.courseBlocks ?? []);
    const state = updates.now();
    const link = (block, text, anchor = "") => {
      const made = document.createElement("a");
      made.href = `${block.url}${anchor}`;
      made.textContent = text;
      const item = document.createElement("li");
      item.append(made);
      return item;
    };
    const wanted = cards.map(namesOf);
    const rank = (block) => {
      const at = wanted.findIndex((names) => names.some((name) => block.names.includes(name)));
      return at < 0 ? wanted.length : at;
    };
    const open = blocks
      .filter((block) => state.stateOf(block.names[0]) === "available")
      .sort((a, b) => rank(a) - rank(b))
      .slice(0, 3)
      .map((block) => {
        const item = link(block, block.title);
        const count = blocks.filter((other) => other.needs.includes(block.names[0])).length;
        if (count) {
          const note = document.createElement("small");
          note.textContent = box.dataset.opens.replace("{count}", String(count));
          item.append(" ", note);
        }
        return item;
      });
    const today = progress.today();
    const waiting = today ? unfinished(blocks, progress.events(), today).slice(0, 5) : [];
    const again = waiting.map(({ block, number }) =>
      link(block, `${block.title}: ${box.dataset.exercise.replace("{number}", number)}`, "#exercises"),
    );
    for (const [name, items] of [["open", open], ["again", again]]) {
      const part = box.querySelector(`.${name}`);
      // Written only on a change: a link in it may hold the focus.
      const list = part.querySelector("ul");
      if (list.textContent !== items.map((item) => item.textContent).join("")) list.replaceChildren(...items);
      part.hidden = !items.length;
    }
    box.hidden = !(again.length || (open.length && (begun || blocks.some((block) => state.isDone(block.names[0])))));
  };

  const show = () => {
    const events = progress.history();
    const done = progress.marks();
    const weakest = schedule.weakest(quizzes, events, Infinity);
    const weak = new Set(weakest.flatMap((one) => one.block.names));
    const begun = new Set(events.map((event) => event.q?.split("#")[0]));
    for (const card of document.querySelectorAll(".paths li[data-block]")) {
      const state = stateOf(namesOf(card), done, weak, begun);
      card.dataset.state = state;
      const badge = card.querySelector(".state");
      badge.textContent = say[state];
      badge.hidden = false;
    }
    const picked = choices.find((choice) => choice.checked)?.value;
    const path = [...document.querySelectorAll(".paths > section")].find((one) => !picked || one.dataset.path === picked);
    const cards = path ? [...path.querySelectorAll("li[data-block]")] : [];
    const go = document.getElementById("go");
    if (cards.length && go) {
      const ready = cards.filter((card) => done(namesOf(card))).length;
      // A block of a course that is not public yet has no page to go to.
      const pages = cards.filter((card) => card.querySelector("a[href]"));
      const next = pages.find((card) => !done(namesOf(card)));
      const link = (next ?? cards[0]).querySelector("a");
      const begunHere = ready || cards.some((card) => card.dataset.state !== "new");
      go.href = link.href;
      go.textContent = begunHere ? say.continue.replace("{block}", link.textContent) : say.start;
      go.hidden = !next;
      const standing = document.getElementById("standing");
      standing.hidden = !begunHere;
      const bar = standing.querySelector("progress");
      bar.max = cards.length;
      bar.value = ready;
      const count = say.doneOf.replace("{done}", String(ready)).replace("{all}", String(cards.length));
      standing.querySelector("span").textContent = ready < cards.length ? count : say.finished;
    }
    showToday(events, weakest);
    showNow(cards, events.length > 0);
  };

  for (const choice of choices) {
    choice.addEventListener("change", () => {
      window.coursePath.set(choice.value);
      show();
    });
  }
  // Another tab, an import, or a return to this page with the back button.
  document.addEventListener("course-progress", show);
  for (const event of ["pageshow", "storage"]) window.addEventListener(event, show);
  show();
})();
