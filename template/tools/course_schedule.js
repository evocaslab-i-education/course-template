// When a question comes back: the ladder of 1, 3, 7, 21 and 60 days, calculated from the answer log.
// Nothing here is stored. A day is the learner's local calendar day, always given from outside.
"use strict";

(() => {
  const LADDER = [1, 3, 7, 21, 60];
  const LEARNED_DAYS = 3;
  // A block is called weak only after this many of its questions were answered; this many blocks are named.
  const ENOUGH_ANSWERED = 3;
  const WEAKEST = 3;
  const DAY = 24 * 60 * 60 * 1000;

  const before = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const number = (day) => Date.parse(`${day}T00:00:00Z`) / DAY;
  const named = (count) => new Date(count * DAY).toISOString().slice(0, 10);

  // The first answer of each day is the one that counts.
  const counted = (events) => {
    const days = new Map();
    const sorted = [...events].sort((a, b) => before(a.day, b.day) || before(a.at, b.at) || before(a.id, b.id));
    for (const event of sorted) if (!days.has(event.day)) days.set(event.day, event);
    return [...days.values()];
  };

  // The state of one question from its answers, or null when it was never answered.
  const track = (events) => {
    const answers = counted(events);
    if (!answers.length) return null;
    let step = 0;
    let due = -Infinity;
    const right = new Set();
    for (const answer of answers) {
      const day = number(answer.day);
      if (answer.result === "wrong") step = 1;
      else if (answer.result === "partly") step = Math.max(step, 1);
      // A right answer before the day it was due changes nothing.
      else if (day >= due) step = Math.min(step + 1, LADDER.length);
      if (answer.result !== "right" || day >= due) due = day + LADDER[step - 1];
      if (answer.result === "right") right.add(answer.day);
    }
    const last = answers[answers.length - 1].result;
    return {
      step,
      due: named(due),
      wrong: last === "wrong",
      missed: last !== "right",
      learned: right.size >= LEARNED_DAYS && last === "right",
      days: answers.map((answer) => answer.day),
    };
  };

  // A question is {q, names, rev, block}: `names` are `q` and its old names. A higher `rev` starts it again.
  const history = (question, events) =>
    track(events.filter((event) => question.names.includes(event.q) && event.rev === question.rev));

  // The answers by question name, so that each question reads only its own.
  const byName = (events) => {
    const found = new Map();
    for (const event of events) {
      if (!found.has(event.q)) found.set(event.q, []);
      found.get(event.q).push(event);
    }
    return found;
  };

  // Today's questions: only answered ones that are due; the day is cut by wrong last time first, then the most
  // overdue for their step, and then mixed so that a block does not follow itself while another is there.
  // `done` counts today's answers to questions that were due when answered; practice before that day is free.
  const plan = (questions, events, today, limit) => {
    const names = byName(events);
    const due = [];
    let done = 0;
    for (const question of questions) {
      const own = question.names.flatMap((name) => names.get(name) ?? []).filter((event) => event.rev === question.rev);
      const found = track(own);
      if (!found) continue;
      if (found.days.includes(today) && track(own.filter((event) => event.day < today))?.due <= today) done += 1;
      if (found.due > today) continue;
      const overdue = (number(today) - number(found.due)) / LADDER[found.step - 1];
      due.push({ question, wrong: found.wrong, overdue });
    }
    due.sort((a, b) => b.wrong - a.wrong || b.overdue - a.overdue || before(a.question.q, b.question.q));
    const rest = due.slice(0, Math.max(limit - done, 0)).map((one) => one.question);
    const waiting = due.length - rest.length;
    const turns = [];
    while (rest.length) {
      const last = turns[turns.length - 1]?.block;
      const other = rest.findIndex((one) => one.block !== last);
      turns.push(...rest.splice(Math.max(other, 0), 1));
    }
    return { turns, waiting, done };
  };

  // The warm-up of a later block: `count` questions of an earlier one. First those that are due, as `plan` orders
  // them, then those never answered, then those due soonest. So without answers it is the first `count`.
  const warm = (questions, events, today, count) => {
    const ranked = questions.map((question, at) => {
      const found = history(question, events);
      if (!found) return { question, at, group: 1 };
      if (found.due > today) return { question, at, group: 2, due: found.due };
      const overdue = (number(today) - number(found.due)) / LADDER[found.step - 1];
      return { question, at, group: 0, wrong: found.wrong, overdue };
    });
    ranked.sort(
      (a, b) =>
        a.group - b.group ||
        (a.group === 0 ? b.wrong - a.wrong || b.overdue - a.overdue : 0) ||
        (a.group === 2 ? before(a.due, b.due) : 0) ||
        a.at - b.at,
    );
    return ranked.slice(0, count).map((one) => one.question);
  };

  // A block is learned when all its questions are, apart from open ones, which nobody checked; it never locks
  // again, it can ask for review.
  const standing = (questions, events, today) => {
    const found = questions.filter((question) => !question.open).map((question) => history(question, events));
    const learned = found.length > 0 && found.every((one) => one?.learned);
    return { learned, review: learned && found.some((one) => one.due <= today) };
  };

  // Other courses that may have questions to review, by name. Their texts are not here, so this page cannot know
  // whether a question still exists there, and gives no number. `blocks` are the blocks of this site: a question of
  // one of them that is not on the page was removed.
  const others = (questions, events, here, today, blocks) => {
    const known = new Set([...blocks, ...questions.flatMap((question) => question.names.map((q) => q.split("#")[0]))]);
    const courses = new Set();
    for (const [q, answers] of byName(events)) {
      const course = q.split("/")[0];
      if (known.has(q.split("#")[0]) || here.includes(course)) continue;
      const rev = Math.max(...answers.map((event) => event.rev));
      if (track(answers.filter((event) => event.rev === rev)).due <= today) courses.add(course);
    }
    return [...courses].sort(before);
  };

  // The weakest blocks of a learner. A block is {names, questions: [[id, rev]]}. A question is missed when its last
  // counted answer (the first one of the last day) is not right. A block stands here with ENOUGH_ANSWERED answered
  // questions or more and at least one missed: the largest share of missed first, then the most missed.
  const weakest = (blocks, events, count = WEAKEST) => {
    const names = byName(events);
    const found = [];
    for (const block of blocks) {
      let answered = 0;
      let missed = 0;
      for (const [id, rev] of block.questions) {
        const own = block.names.flatMap((name) => names.get(`${name}#${id}`) ?? []).filter((event) => event.rev === rev);
        const state = track(own);
        if (!state) continue;
        answered += 1;
        if (state.missed) missed += 1;
      }
      if (answered >= ENOUGH_ANSWERED && missed) found.push({ block, missed, answered });
    }
    found.sort((a, b) => b.missed / b.answered - a.missed / a.answered || b.missed - a.missed);
    return found.slice(0, count);
  };

  const schedule = { track, plan, warm, standing, others, weakest };
  if (typeof module !== "undefined") module.exports = schedule;
  if (typeof window !== "undefined") window.courseSchedule = schedule;
})();
