// The learner's answer log (course-progress/2): in localStorage, exported to and imported from a file.
// Nothing is sent from here; course_live.js sends the log of a site that a learning system opened.
// Only facts are stored; two logs merge by taking every event once.
// A file is untrusted: it is checked whole before anything is written, and no text of it reaches the page.
// An event with a wrong or future time is set aside (`aside`): not counted, never thrown away.
"use strict";

(() => {
  const FORMAT = "course-progress/2";
  const KEY = FORMAT;
  // The marks of the first version: {"<course>/<slot>": "done"}. Read, never written.
  const OLD = "course-progress/1";
  const EXPORTED = "course-progress-export";
  // What a browser keeps for one address, about: a longer file is no log of ours.
  const LIMIT = 5 * 1024 * 1024;
  const EPOCH = "1970-01-01T00:00:00Z";
  const TIME = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/;
  const DAY = /^\d{4}-\d\d-\d\d$/;
  const RESULTS = ["right", "wrong", "partly"];
  const WEEK = 7 * 24 * 60 * 60 * 1000;
  const MANY = 50;
  const AHEAD = 24 * 60 * 60 * 1000;

  const refuse = (code) => Object.assign(new Error(code), { code });
  const isMapping = (value) => value !== null && typeof value === "object" && !Array.isArray(value);
  const isName = (value) => typeof value === "string" && value.length > 0 && value.length <= 200;
  const before = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  const stamp = (date) => `${date.toISOString().slice(0, 19)}Z`;
  // A time of the calendar in our one form: `2026-02-30T..` and year 10000 are none.
  const isTime = (value) =>
    typeof value === "string" && TIME.test(value) && !Number.isNaN(Date.parse(value)) && stamp(new Date(value)) === value;
  const isDay = (value) => typeof value === "string" && DAY.test(value) && isTime(`${value}T00:00:00Z`);

  // Keys in one order, so that the same log is always the same bytes. `fromEntries` keeps `__proto__` a plain key.
  const canonical = (value) => {
    if (Array.isArray(value)) return value.map(canonical);
    if (!isMapping(value)) return value;
    return Object.fromEntries(Object.keys(value).sort(before).map((key) => [key, canonical(value[key])]));
  };

  const empty = () => ({ format: FORMAT, events: [] });

  // Of two different values with one name the smaller text wins, whichever side it came from.
  const pick = (a, b) => (a === undefined || JSON.stringify(b) < JSON.stringify(a) ? b : a);

  // Every event once, sorted by time and id. Of two events with one id the first stays: an event never changes,
  // so two honest devices hold the same content under an id, and their merge is the same in both orders.
  const merge = (...logs) => {
    const top = new Map();
    const events = new Map();
    const aside = new Map();
    for (const log of logs) {
      for (const key of Object.keys(log)) {
        if (!["format", "events", "aside"].includes(key)) top.set(key, pick(top.get(key), canonical(log[key])));
      }
      for (const event of log.events) if (!events.has(event.id)) events.set(event.id, canonical(event));
      for (const entry of log.aside ?? []) aside.set(JSON.stringify(canonical(entry)), canonical(entry));
    }
    const sorted = [...events.values()].sort((a, b) => before(a.at, b.at) || before(a.id, b.id));
    const rest = [...aside.keys()].sort(before).map((key) => aside.get(key));
    const kept = rest.length ? [["aside", rest]] : [];
    return canonical(Object.fromEntries([...top, ...kept, ["format", FORMAT], ["events", sorted]]));
  };

  const text = (log) => `${JSON.stringify(canonical(log))}\n`;

  // An unknown type or key is kept; a known one must have the right form.
  const isEvent = (event) => {
    if (!isMapping(event) || !isName(event.id) || typeof event.type !== "string") return false;
    if (!isTime(event.at)) return false;
    if (event.type !== "answer" && event.type !== "block") return true;
    if (!isDay(event.day)) return false;
    if (event.type === "block") return isName(event.block) && typeof event.done === "boolean";
    const seed = event.seed === undefined || (Number.isInteger(event.seed) && event.seed >= 0 && event.seed < 2 ** 32);
    const picked = event.pick === undefined || (Array.isArray(event.pick) && event.pick.every(isName));
    return isName(event.q) && Number.isInteger(event.rev) && event.rev >= 1 && RESULTS.includes(event.result) && seed && picked;
  };

  // The form of a log, its events not yet checked. Throws with `code` "invalid" or "newer".
  const load = (content) => {
    let log;
    try {
      log = canonical(JSON.parse(content));
    } catch {
      throw refuse("invalid");
    }
    const version = isMapping(log) && typeof log.format === "string" && /^course-progress\/(\d+)/.exec(log.format);
    if (version && Number(version[1]) > 2) throw refuse("newer");
    const lists = version && Array.isArray(log.events) && (log.aside === undefined || Array.isArray(log.aside));
    if (!lists || log.format !== FORMAT) throw refuse("invalid");
    return log;
  };

  // A file to import: one bad event refuses it whole.
  const parse = (content) => {
    if (content.length > LIMIT) throw refuse("invalid");
    const log = load(content);
    if (!log.events.every(isEvent)) throw refuse("invalid");
    return log;
  };

  // Count what is good at `now` and set the rest aside; what was set aside returns once it is good.
  const settle = (log, now) => {
    const good = (event) => isEvent(event) && Date.parse(event.at) <= now.getTime() + AHEAD;
    const all = [...log.events, ...(log.aside ?? [])];
    return { ...log, events: all.filter(good), aside: all.filter((entry) => !good(entry)) };
  };

  const oldMarks = (content) => {
    try {
      const saved = JSON.parse(content ?? "{}");
      if (!isMapping(saved)) return empty();
      // The same id on every device; the earliest time, so that any real event wins.
      const events = Object.keys(saved)
        .filter((block) => saved[block] === "done" && isName(`v1.${block}`))
        .map((block) => ({ id: `v1.${block}`, at: EPOCH, day: EPOCH.slice(0, 10), type: "block", block, done: true }));
      return { format: FORMAT, events };
    } catch {
      return empty();
    }
  };

  const randomId = () =>
    [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => (byte % 36).toString(36)).join("");
  const localDay = (date) =>
    [date.getFullYear(), date.getMonth() + 1, date.getDate()].map((part) => String(part).padStart(2, "0")).join("-");

  // `storage` is localStorage or null (turned off); `clock` returns the time now. A `name` makes a log of its
  // own, beside the common one; it takes nothing from that or from the marks of the first version.
  const createStore = (storage, clock = () => new Date(), name = "") => {
    const own = name ? `${KEY}/${name}` : KEY;
    const exportedAt = name ? `${EXPORTED}/${name}` : EXPORTED;
    // What could not be written: kept while the page is open, so that the export still has it.
    let unsaved = empty();
    let failed = storage === null;

    const get = (key) => {
      try {
        return storage?.getItem(key) ?? null;
      } catch {
        failed = true;
        return null;
      }
    };

    // The log as last read or written, with the stored texts it comes from: parsing 15,000 events takes too long
    // to do on every answer. It is never changed in place. A log with entries set aside is read again each time,
    // because they count again when the clock reaches them.
    let cache = null;

    // `raw` is the stored text of a log that this version cannot read; it is then left as it is.
    const stored = () => {
      const saved = get(own);
      const marked = name ? null : get(OLD);
      // A clock that was set back makes it read again: an event may now lie in the future.
      if (cache && cache.saved === saved && cache.marked === marked && cache.from <= clock().getTime()) return cache;
      const old = oldMarks(marked);
      try {
        const kept = saved === null ? empty() : load(saved);
        const now = clock();
        const found = { log: merge(settle(kept, now), old), raw: null, saved, marked, from: now.getTime() };
        cache = found.log.aside ? null : found;
        return found;
      } catch {
        return { log: old, raw: saved };
      }
    };

    const current = () =>
      unsaved.events.length || unsaved.aside ? merge(stored().log, settle(unsaved, clock())) : stored().log;

    // `keep` holds what could not be written, so that the export still has it.
    const save = (log, keep = true) => {
      const { raw } = stored();
      try {
        if (raw !== null || storage === null) throw refuse("unsaved");
        // `log` comes from `merge` or `added`, so its keys already stand in order.
        const written = `${JSON.stringify(log)}\n`;
        storage.setItem(own, written);
        cache = log.aside ? null : { log, raw: null, saved: written, marked: name ? null : get(OLD), from: clock().getTime() };
        unsaved = empty();
        failed = false;
        return true;
      } catch {
        if (keep) unsaved = log;
        failed = true;
        return false;
      }
    };

    // A merged log with one new event at its place; the same as `merge`, without the work on all the others.
    const added = (log, event) => {
      let low = 0;
      let high = log.events.length;
      while (low < high) {
        const middle = (low + high) >> 1;
        const other = log.events[middle];
        if ((before(other.at, event.at) || before(other.id, event.id)) < 0) low = middle + 1;
        else high = middle;
      }
      const events = log.events.slice();
      events.splice(low, 0, canonical(event));
      return { ...log, events };
    };

    // The last mark of any of the names of a block.
    const marks = () => {
      const events = current().events.filter((event) => event.type === "block");
      return (names) => events.findLast((event) => names.includes(event.block))?.done === true;
    };

    // Add an event; `names` are the names of its block. Returns false when the browser did not keep it.
    const add = (fields, names = []) => {
      const log = current();
      const now = clock();
      // A click comes after all that this log knows of the block, also from a device with a fast clock,
      // but never past the time that counts.
      const last = log.events.findLast((event) => event.type === "block" && names.includes(event.block));
      let at = stamp(now);
      if (last && at <= last.at) at = stamp(new Date(Math.min(Date.parse(last.at) + 1000, now.getTime() + AHEAD)));
      return save(added(log, { ...fields, id: randomId(), at, day: localDay(now) }));
    };

    const history = () => current().events.filter((event) => event.type === "answer");
    // The marks of all blocks as events, for course_updates.js.
    const blocks = () => current().events.filter((event) => event.type === "block");
    const answers = () => history().length;
    // `version` of the block that was finished: optional, and any reader may ignore it.
    const mark = (block, was, done, version) =>
      add({ type: "block", block, done, ...(done && version ? { version } : {}) }, [block, ...was]);

    return {
      add,
      history,
      blocks,
      marks,
      mark,
      events: () => current().events,
      // Events from the learner's other log or device; a bad one is left out.
      absorb(events) {
        const good = settle({ format: FORMAT, events }, clock()).events;
        if (good.length) save(merge(current(), { format: FORMAT, events: good }));
      },
      // Forget events that another log keeps now, also marks of the first version.
      remove(ids) {
        if (stored().raw !== null) return;
        const gone = new Set(ids);
        const events = current().events.filter((event) => !gone.has(event.id));
        const marked = name ? null : get(OLD);
        // The log first: without it the old marks are all there is.
        if (!save({ ...current(), events }, false) || marked === null) return;
        const rest = oldMarks(marked).events.filter((event) => !gone.has(event.id));
        try {
          if (rest.length) storage.setItem(OLD, JSON.stringify(Object.fromEntries(rest.map(({ block }) => [block, "done"]))));
          else storage.removeItem(OLD);
        } catch {
          failed = true;
        }
      },
      // A log that cannot be read is exported as it is, or beside the answers given since.
      exportText() {
        const { raw } = stored();
        if (raw === null) return text(current());
        const since = current();
        return since.events.length ? text(merge(since, { events: [], aside: [raw] })) : raw;
      },
      // Returns what happened; throws before anything is written when the file is not good.
      importText(content) {
        const file = settle(parse(content), clock());
        if (stored().raw !== null) throw refuse("unreadable");
        const all = current();
        const mine = new Map(all.events.map((event) => [event.id, JSON.stringify(event)]));
        const conflicts = file.events.filter(
          (event) => mine.has(event.id) && mine.get(event.id) !== JSON.stringify(canonical(event)),
        ).length;
        const merged = merge(all, file);
        const saved = save(merged, false);
        return { saved, conflicts, added: merged.events.length - all.events.length, aside: file.aside.length };
      },
      clear() {
        unsaved = empty();
        cache = null;
        for (const key of name ? [own, exportedAt] : [own, OLD, exportedAt]) {
          try {
            storage?.removeItem(key);
          } catch {
            failed = true;
          }
        }
      },
      state: () => ({ unsaved: failed, unreadable: stored().raw !== null, aside: current().aside?.length ?? 0 }),
      // Offer the export while there are answers that no recent file holds.
      offer() {
        const count = answers();
        if (!count) return false;
        try {
          const last = JSON.parse(get(exportedAt));
          return !(count - last.answers < MANY && clock() - Date.parse(last.at) < WEEK);
        } catch {
          return true;
        }
      },
      exported() {
        try {
          storage?.setItem(exportedAt, JSON.stringify({ at: stamp(clock()), answers: answers() }));
        } catch {
          failed = true;
        }
      },
      today: () => localDay(clock()),
    };
  };

  // Storage that lasts as long as the page.
  const memory = () => {
    const items = new Map();
    return {
      getItem: (key) => items.get(key) ?? null,
      setItem: (key, value) => void items.set(key, String(value)),
      removeItem: (key) => void items.delete(key),
      key: (index) => [...items.keys()][index] ?? null,
      get length() {
        return items.size;
      },
    };
  };

  // The end of a fragment that is for course_live.js, and the rest of it.
  const split = (hash) => {
    const found = /(?:^#?|&)lms-(connect|code)(?:&lms)?=?([\w%.-]*)$/.exec(hash);
    return found && { rest: hash.slice(0, found.index), kind: found[1], value: found[2] };
  };

  if (typeof module !== "undefined") module.exports = { createStore, memory, merge, parse, split, text };
  if (typeof document === "undefined") return;

  let storage = null;
  try {
    storage = window.localStorage;
  } catch {
    // Storage is turned off: the page says so.
  }
  // What this tab keeps for course_live.js. Taken out at once: every course of this address can read it there.
  const { src } = document.currentScript;
  const root = new URL(".", src).href;
  const keys = { next: `course-live-next/${root}`, asked: `course-live-asked/${root}` };
  let tab = null;
  const take = (key) => {
    try {
      tab = window.sessionStorage;
      const kept = JSON.parse(tab.getItem(key));
      tab.removeItem(key);
      return kept;
    } catch {
      return null;
    }
  };
  const next = take(keys.next);
  const asked = take(keys.asked);
  // Out of the address at once too: the browser keeps that in its history.
  const strip = (rest) => {
    history.replaceState(null, "", `${location.pathname}${location.search}`);
    if (/^#./.test(rest ?? "")) location.replace(rest);
  };
  const opened = split(location.hash);
  if (opened) strip(opened.rest || asked?.rest);
  const plain = createStore(storage);
  // The log of this browser. When a learning system opened the site, one in memory until course_live.js is here.
  const local = (store, state) => ({ store, state: () => state, live: () => false, unsent: () => 0, flush() {} });
  let leaving = false;
  const isOpened = Boolean(opened || next || asked || history.state?.courseLive);
  let session = isOpened ? local(createStore(memory()), "opening") : local(plain, "off");
  const box = document.getElementById("progress");
  const say = box.dataset;
  const warning = box.querySelector('[role="alert"]');
  const status = box.querySelector('[role="status"]');

  const download = () => {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(new Blob([session.store.exportText()], { type: "application/json" }));
    link.download = `course-progress-${session.store.today()}.json`;
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    session.store.exported();
    update();
  };

  // A line that asks for an export, or null.
  const offer = () => {
    // What was sent is not lost with this browser.
    if (session.state() === "on" || !session.store.offer()) return null;
    const line = document.createElement("p");
    const button = document.createElement("button");
    line.textContent = `${say.offer} `;
    button.type = "button";
    button.className = "ui-chip";
    button.textContent = say.export;
    button.addEventListener("click", () => {
      // The line goes: focus moves to the next control, in the quiz or in the progress box.
      const next = line.closest(".run")?.querySelector("button") ?? box.querySelector("summary");
      download();
      line.remove();
      next.focus();
    });
    line.append(button);
    return line;
  };

  // The blocks to look at again, from the log and the list of quizzes that the build wrote. Nothing to say: empty.
  let shown = "";
  const weak = () => {
    const found = window.courseSchedule?.weakest(window.courseQuizzed ?? [], session.store.history()) ?? [];
    const key = JSON.stringify(found.map((one) => [one.block.url, one.missed, one.answered]));
    // Written only on a change: a link in it may hold the focus.
    if (key === shown) return;
    shown = key;
    const make = (name, text) => {
      const made = document.createElement(name);
      made.textContent = text;
      return made;
    };
    const list = make("ul", "");
    for (const { block, missed, answered } of found) {
      const item = make("li", "");
      const link = make("a", block.title);
      link.href = `${say.up}${block.url}`;
      item.append(link, `: ${say.missed.replace("{count}", String(missed)).replace("{all}", String(answered))}`);
      list.append(item);
    }
    const heading = make("p", "");
    heading.append(make("strong", say.weak));
    box.querySelector(".weak").replaceChildren(...(found.length ? [heading, make("p", say.weakRule), list] : []));
  };

  const update = () => {
    weak();
    const state = session.store.state();
    const found = [
      state.unreadable ? say.unreadable : state.unsaved ? say.unsaved : "",
      state.aside ? say.aside.replace("{count}", String(state.aside)) : "",
    ]
      .filter(Boolean)
      .join(" ");
    // Set only on a change: an alert is read out each time it is written.
    if (warning.textContent !== found) warning.textContent = found;
    // An offer that stays is not written again: it may hold the focus.
    const place = box.querySelector(".offer");
    const line = offer();
    if (!line || !place.firstChild) place.replaceChildren(...(line ? [line] : []));
  };

  const changed = () => {
    update();
    document.dispatchEvent(new Event("course-progress"));
  };

  window.courseProgress = {
    // The log may change to the learner's own one after the page is shown.
    marks: () => session.store.marks(),
    history: () => session.store.history(),
    blocks: () => session.store.blocks(),
    events: () => session.store.events(),
    absorb(events) {
      session.store.absorb(events);
      changed();
      void session.flush();
    },
    today: () => session.store.today(),
    mark(block, was, done) {
      session.store.mark(block, was, done, window.courseUpdates?.version(block));
      update();
      void session.flush();
    },
    add(fields) {
      session.store.add(fields);
      update();
      void session.flush();
    },
    clear() {
      const live = session.live();
      // The other side keeps what it got: there a mark goes only with an event that takes it back.
      if (live) session.unmark();
      else session.store.clear();
      status.textContent = live ? say.liveCleared : say.cleared;
      changed();
      void session.flush();
    },
    offer,
    // course.js leaves the start page for the learner's language: that page connects then. Null: stay here.
    carry(href) {
      if (!isOpened) return href;
      if (opened?.kind !== "connect") return null;
      leaving = true;
      if (asked) tab.setItem(keys.asked, JSON.stringify(asked));
      return href + "#lms-connect" + (opened.value && "&lms=" + opened.value);
    },
    // A quiz is done: ask the browser not to drop the storage when the disk is full.
    finished() {
      navigator.storage?.persist?.().catch(() => {});
      update();
    },
  };

  box.querySelector(".export").addEventListener("click", download);
  const file = box.querySelector('input[type="file"]');
  file.addEventListener("change", async () => {
    const [chosen] = file.files;
    if (!chosen) return;
    status.textContent = "";
    try {
      if (chosen.size > LIMIT) throw refuse("invalid");
      const { saved, added, conflicts } = session.store.importText(await chosen.text());
      const kept = conflicts ? ` ${say.conflicts.replace("{count}", String(conflicts))}` : "";
      status.textContent = saved ? say.imported.replace("{count}", String(added)) + kept : say.failed;
      changed();
      void session.flush();
    } catch (error) {
      status.textContent = say[error.code] ?? say.invalid;
    }
    // The same file can be chosen again.
    file.value = "";
  });

  // Safari deletes what a site stored after some days without a visit; the home screen app is exempt.
  const standalone = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
  if (navigator.vendor.startsWith("Apple") && !standalone) box.querySelector(".safari").hidden = false;
  window.addEventListener("storage", update);
  box.hidden = false;
  if (isOpened) {
    // After every script of the page: course.js may go to another page, which connects instead.
    document.addEventListener("DOMContentLoaded", () => {
      if (leaving) return;
      const early = session.store;
      const script = document.createElement("script");
      script.src = new URL("course_live.js", src).href;
      script.addEventListener("load", () => {
        const named = (name) => createStore(storage, undefined, name);
        const shown = () => update();
        const found = { found: opened, next, asked, tab, keys };
        session = window.courseLive.open(found, { plain, named, early, storage, changed, shown });
        changed();
      });
      script.addEventListener("error", () => {
        plain.absorb(early.events());
        session = local(plain, "none");
        box.querySelector(".live").textContent = say.liveNone;
        changed();
      });
      document.head.append(script);
    });
  }
  // Connect again. A code that nobody asked for only goes out of the address.
  window.addEventListener("hashchange", () => {
    const found = split(location.hash);
    if (found?.kind === "connect") location.reload();
    else if (found) strip(found.rest);
  });
  update();
})();
