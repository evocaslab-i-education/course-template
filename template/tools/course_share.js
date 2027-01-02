// The share file (course-share/1): what a learner may give to the authors of a course or to a teacher. It is made
// from the answer log, shown in full, and saved only when asked; nothing is sent from here. It holds no name, no
// typed text and no time finer than a week, and only blocks and questions that this site has, so no other course
// of the same address and no text of an imported file gets in. `course.py stops` reads a folder of such files.
"use strict";

(() => {
  const FORMAT = "course-share/1";
  // The id of a choice, and the number of a line to pick: nothing longer or freer goes into the file.
  const PICK = /^[a-z0-9]+(-[a-z0-9]+)*$/;
  const EXERCISE = /^exercise-[1-9]\d{0,3}$/;
  const DAY = 24 * 60 * 60 * 1000;

  const before = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const number = (day) => Date.parse(`${day}T00:00:00Z`) / DAY;

  // The week of ISO 8601 of a day: it belongs to the year of its Thursday.
  const week = (day) => {
    const thursday = new Date((number(day) - ((new Date(number(day) * DAY).getUTCDay() + 6) % 7) + 3) * DAY);
    const year = thursday.getUTCFullYear();
    const first = Date.UTC(year, 0, 1) / DAY;
    return `${year}-W${String(Math.floor((thursday.getTime() / DAY - first) / 7) + 1).padStart(2, "0")}`;
  };

  // One line about a question: how often it was answered, how the first try went, and a week or more later.
  const summary = (events) => {
    const sorted = [...events].sort((a, b) => before(a.day, b.day) || before(a.at, b.at) || before(a.id, b.id));
    const [first] = sorted;
    const later = sorted.find((event) => number(event.day) >= number(first.day) + 7);
    const pick = first.result === "wrong" ? (first.pick ?? []).filter((one) => one.length <= 40 && PICK.test(one)) : [];
    return {
      tries: Math.min(sorted.length, 1000),
      first: first.result,
      ...(pick.length ? { pick: [...new Set(pick)].sort(before).slice(0, 20) } : {}),
      week: week(first.day),
      ...(later ? { later: later.result } : {}),
    };
  };

  // `blocks` are those of blocks.<lang>.js, `quizzed` those of quizzed.<lang>.js. Null: nothing to share.
  const shareOf = (events, course, blocks, quizzed) => {
    const known = new Map();
    for (const block of blocks) for (const name of block.names) if (!known.has(name)) known.set(name, block);
    for (const block of blocks) known.set(block.names[0], block);
    const questions = new Map(
      quizzed.flatMap((one) => one.questions.map(([id, rev]) => [`${one.names[0]}#${id}`, rev])),
    );

    const answered = new Map();
    const marks = new Map();
    for (const event of events) {
      if (event.type === "block") {
        const block = known.get(event.block);
        if (block) marks.set(block.names[0], event);
        continue;
      }
      if (!["answer", "exercise"].includes(event.type) || typeof event.q !== "string") continue;
      if (!["right", "wrong", "partly"].includes(event.result)) continue;
      const at = event.q.lastIndexOf("#");
      const block = known.get(event.q.slice(0, at));
      const q = event.q.slice(at + 1);
      if (!block) continue;
      const [name] = block.names;
      // An answer to an older version of a question says nothing about the one that stands now.
      const current = event.type === "answer" ? questions.get(`${name}#${q}`) === event.rev : EXERCISE.test(q);
      if (!current) continue;
      const key = `${name}#${q}`;
      if (!answered.has(key)) answered.set(key, { block: name, q, rev: event.rev, events: [] });
      const one = answered.get(key);
      // A result of an exercise carries the version of its block: a newer one starts it again.
      if (event.rev > one.rev) Object.assign(one, { rev: event.rev, events: [] });
      if (event.rev === one.rev) one.events.push(event);
    }

    const answers = [...answered.keys()].sort(before).map((key) => {
      const { block, q, rev, events: own } = answered.get(key);
      return { block, q, rev, ...summary(own) };
    });
    const started = new Set(answers.map((one) => one.block));
    for (const [name, mark] of marks) if (mark.done === true) started.add(name);
    const listed = [...started].sort(before).map((name) => {
      const mark = marks.get(name);
      const finished = mark?.done === true;
      const version = finished && Number.isInteger(mark.version) ? mark.version : known.get(name).version;
      return { block: name, version: Number.isInteger(version) && version >= 1 ? version : 1, finished };
    });
    return listed.length ? { format: FORMAT, course, blocks: listed, answers } : null;
  };

  // A line for each block and each answer, so that a person can read the whole file.
  const text = (share) => {
    const list = (items) => (items.length ? `[\n${items.map((one) => `    ${JSON.stringify(one)}`).join(",\n")}\n  ]` : "[]");
    return `{
  "format": ${JSON.stringify(share.format)},
  "course": ${JSON.stringify(share.course)},
  "blocks": ${list(share.blocks)},
  "answers": ${list(share.answers)}
}
`;
  };

  if (typeof module !== "undefined") module.exports = { shareOf, text, week };
  if (typeof document === "undefined") return;

  const box = document.querySelector("#progress .share");
  const progress = window.courseProgress;
  if (!box || !progress) return;
  const say = box.dataset;
  const course = document.body.dataset.course;
  const show = box.querySelector(".show");
  const shown = box.querySelector(".shown");
  const status = box.querySelector('[role="status"]');
  const file = shown.querySelector("pre");
  // Styled here: a page does not pay for it before.
  Object.assign(file.style, { maxHeight: "20rem", overflow: "auto", whiteSpace: "pre-wrap", overflowWrap: "anywhere" });

  const draw = () => {
    const share = shareOf(progress.events(), course, window.courseBlocks ?? [], window.courseQuizzed ?? []);
    file.textContent = share ? text(share) : "";
    shown.hidden = !share;
    status.textContent = share ? "" : say.empty;
  };
  // In place of the loader of course_progress.js.
  show.onclick = draw;
  // What is saved is what is shown.
  shown.querySelector(".save").addEventListener("click", () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([file.textContent], { type: "application/json" }));
    link.download = `course-share-${course}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    status.textContent = say.saved;
  });
  // The log changed: what is shown is old.
  document.addEventListener("course-progress", () => {
    shown.hidden = true;
    status.textContent = "";
  });
  // This script comes with the first press of the button.
  draw();
})();
