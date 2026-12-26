// Live progress: a page that a learning system opened gets a one-time code from it, and sends the learner's log there.
// Without that this file is not even loaded, and nothing is sent. The contract is in docs/tree-format.md of the template.
//
// The page asks first: it keeps a secret in its tab and shows the learning system only the SHA-256 of it. A code that
// this tab did not ask for is ignored, so a link of somebody else cannot connect a learner to their account.
//
// A course hosted elsewhere has no `/-/live.json`: the link names the instance (`#lms-connect&lms=<origin>`), the learner
// is asked before the first use of it, and its token goes to no storage: each page asks for its own.
//
// All courses of one address share its storage, so a script of another course can read what is stored there. The token
// is never in localStorage and never in an address: it lives in this page and in the state of its history entry, and
// waits in the sessionStorage of the tab only from a click until the next page takes it out.
"use strict";

(() => {
  const FORMAT = "course-live/1";
  const WHERE = "/-/live.json";
  const LOGS = "live/";
  const MARKER = "lms-connect";
  // A link is followed at once; an access that was not taken by then is dropped.
  const HANDOVER_TIME = 60 * 1000;
  // To sign in at the learning system, also with a second factor.
  const ASK_TIME = 15 * 60 * 1000;
  // Under the 256 KiB that a request may have; a request that may outlive its page has less.
  const BATCH = 200 * 1000;
  const OUTLIVES = 60 * 1000;
  const RETRY = 30 * 1000;
  const PATIENCE = 15 * 1000;
  // A refusal this close to the end of the token is its end, not a sign-out.
  const MARGIN = 30 * 1000;
  const NAME = /^[\w-]{1,200}$/;

  const isName = (value) => typeof value === "string" && NAME.test(value);
  const isGrant = (grant) =>
    Boolean(grant) && [grant.token, grant.log, grant.session].every(isName) && Number.isFinite(grant.until);
  const isNew = (kept, time, now) => Boolean(kept) && now - kept.at >= 0 && now - kept.at <= time;

  const hex = (bytes) => [...bytes].map((byte) => byte.toString(16).padStart(2, "0")).join("");
  const randomName = (length) => hex(crypto.getRandomValues(new Uint8Array(length)));
  const markerFor = (lms) => (lms ? `${MARKER}&lms=${encodeURIComponent(lms)}` : MARKER);
  const withMarker = (href, lms) => `${href}${href.includes("#") ? "&" : "#"}${markerFor(lms)}`;

  // The instance that a link names: an https origin, or http on this computer. Else null.
  const instance = (raw) => {
    try {
      const url = new URL(decodeURIComponent(raw));
      const local = url.protocol === "http:" && ["localhost", "127.0.0.1"].includes(url.hostname);
      return (url.protocol === "https:" || local) && url.origin === decodeURIComponent(raw) ? url.origin : null;
    } catch {
      return null;
    }
  };

  // The page of this course at the learning system, when it names one of its own.
  const homeOf = (address, connect) => {
    try {
      const { origin, protocol, href } = new URL(address);
      return /^https?:$/.test(protocol) && origin === new URL(connect).origin ? href : null;
    } catch {
      return null;
    }
  };

  // What to say beside the done mark: "saved" in the account, "kept" in this browser only, or nothing.
  const savedNote = ({ done, state, unsent }) => {
    if (!done || state === "opening") return "";
    if (["ended", "none", "insecure"].includes(state)) return "kept";
    if (!unsent) return "saved";
    return state === "on" ? "" : "kept";
  };

  // The page of this course that a link opens, or null. A link in a drawing is an SVG element, whose `href` is no text.
  const pageOf = (link, base, root) => {
    let there;
    try {
      there = new URL(link.getAttribute("href"), base);
    } catch {
      return null;
    }
    const [address] = there.href.split("#");
    // Not a study pack or an archive: no script of ours runs there.
    return address.startsWith(root) && /(?:\/|\.html)$/.test(address) ? there.href : null;
  };

  // The key of the progress of the first version of the site.
  const FIRST = "course-progress/1";

  // A storage that throws (full, turned off) only loses what it would have kept.
  const quietly = (work, otherwise = null) => {
    try {
      return work() ?? otherwise;
    } catch {
      return otherwise;
    }
  };
  const keysOf = (storage, prefix) =>
    quietly(
      () =>
        Array.from({ length: storage?.length ?? 0 }, (_, index) => storage.key(index)).filter((key) =>
          key?.startsWith(prefix),
        ),
      [],
    );

  // `plain` is the log of this browser, `named(name)` the log of one enrolment and `early` one in memory only, with
  // what was done before this file was here. `code` goes with the `verifier` that this tab kept; `connect` asks for one.
  // `keep` puts the grant where a reload of the page finds it; `changed` says that another log is shown now.
  const createSession = (env) => {
    const { course, storage, plain, named, early, request, digest, ask = () => false, go } = env;
    const { changed = () => {}, shown = () => {}, keep = () => {}, now = Date.now, later = setTimeout } = env;
    const { consent = () => false, blocks = [] } = env;
    let code = isName(env.code) && isName(env.verifier) ? env.code : null;
    let grant = isGrant(env.grant) ? env.grant : null;
    let verifier = null;
    let host = null;
    const lms = env.grant?.lms ?? env.lms ?? null;
    // Stays after a sign-out: the way back is no secret.
    let home = grant?.home ?? null;
    let state;
    let known = new Set();
    let running = null;
    let again = false;
    let timer = null;
    // After a sign-out: the log that still holds unsent answers, and whether it was removed.
    let left = null;
    let removed = false;
    // Whether the learner's log on the other side was asked for, so that nothing in it counts as a stray.
    let compared = Boolean(grant);

    const nameOf = (log) => `${LOGS}${course}/${log}`;
    const sentKey = (log) => `course-live-sent/${course}/${log}`;
    const ownerKey = (log) => `course-live-owner/${course}/${log}`;
    // The person at this browser chose to keep the log of somebody else.
    const keptKey = (log) => `course-live-kept/${course}/${log}`;
    // The strays that the learner of a log did not take, by id.
    const refusedKey = (log) => `course-live-strays/${course}/${log}`;

    // Until the code is changed, answers are kept in memory: nobody knows yet whose they are.
    const opens = !grant && Boolean(code || env.connect);
    let store = grant ? named(nameOf(grant.log)) : opens ? early : plain;
    if (store !== early) store.absorb(early.events());
    state = grant ? "on" : opens ? "opening" : "none";

    const set = (next) => {
      state = next;
      shown();
    };

    const idsAt = (key) => {
      const saved = quietly(() => JSON.parse(storage?.getItem(key)), []);
      return new Set(Array.isArray(saved) ? saved : []);
    };
    const sentOf = (log) => idsAt(sentKey(log));
    const unsentOf = (log) => {
      const sent = sentOf(log);
      return named(nameOf(log)).events().filter((event) => !sent.has(event.id)).length;
    };

    const forget = (log) => {
      named(nameOf(log)).clear();
      for (const key of [sentKey(log), ownerKey(log), keptKey(log), refusedKey(log)]) quietly(() => storage?.removeItem(key));
    };

    // Logs in this browser that somebody has to decide about: those of other enrolments in this course, also one
    // without an owner; after a sign-out the learner's own one with unsent answers.
    const others = () => {
      if (!grant) return left === null ? [] : [left];
      const prefixes = [ownerKey(""), `course-progress/2/${nameOf("")}`];
      const logs = prefixes.flatMap((prefix) => keysOf(storage, prefix).map((key) => key.slice(prefix.length)));
      const undecided = (log) => log !== grant.log && quietly(() => storage?.getItem(keptKey(log))) === null;
      return [...new Set(logs)].filter(undecided);
    };

    // Answers of this course in the common log: given after a sign-out, or before the first sign-in. They may be of
    // anybody at this browser, so the learner is asked, and nothing is sent or shown before a yes.
    const ofCourse = ({ block, q }) => {
      const name = typeof block === "string" ? block : typeof q === "string" ? q.split("#")[0] : "";
      return name.startsWith(`${course}/`) || blocks.includes(name);
    };
    // The marks of the first version have their block as id, see oldMarks in course_progress.js.
    const dropOld = (moved) =>
      quietly(() => {
        const old = JSON.parse(storage.getItem(FIRST) ?? "null");
        if (!old) return;
        const rest = Object.entries(old).filter(([block]) => !moved.has(`v1.${block}`));
        if (rest.length) storage.setItem(FIRST, JSON.stringify(Object.fromEntries(rest)));
        else storage.removeItem(FIRST);
      });
    let refused = new Set();
    const strays = () => {
      if (!grant || !compared) return [];
      const found = plain.events().filter(ofCourse);
      if (!found.length) return found;
      const mine = new Set(store.events().map((event) => event.id));
      const not = idsAt(refusedKey(grant.log));
      return found.filter(({ id }) => !mine.has(id) && !not.has(id) && !refused.has(id));
    };

    // The learner signed out, or may not take part any more. What the learning system has goes from this browser, so
    // that the next person here does not find it; answers that it does not have stay until somebody decides.
    // When the learner signed in again meanwhile, the log belongs to the later session; the tabs of one share its name.
    const end = () => {
      const { log, session } = grant;
      if ([null, session].includes(quietly(() => storage?.getItem(ownerKey(log))))) {
        if (unsent().length) left = log;
        else {
          forget(log);
          removed = true;
        }
      }
      grant = null;
      keep(null);
      store = plain;
      set("ended");
      changed();
    };

    // As without a learning system: the answers stay in this browser.
    const alone = (why) => {
      plain.absorb(early.events());
      store = plain;
      set(why);
      changed();
    };

    // The places come from the host of the site. Only a host that has none leaves the instance to the link, and then
    // the learner is asked first: a link alone must not name who gets the answers.
    const places = async () => {
      if (host) return host;
      const reply = await request(WHERE, { cache: "no-store", credentials: "omit", signal: AbortSignal.timeout(PATIENCE) });
      if (reply.status === 404 && lms) {
        host = { url: `${lms}/-/api/v1/progress/live`, connect: `${lms}/connect`, lms };
        return host;
      }
      const found = reply.ok ? await reply.json() : null;
      const isWeb = (address) => /^https?:$/.test(new URL(address).protocol);
      if (found?.format !== FORMAT || !isWeb(found.url) || !isWeb(found.connect)) throw new Error("no live progress");
      host = found;
      return host;
    };

    const call = async (path, method, body) => {
      const headers = {};
      if (grant) headers.authorization = `Bearer ${grant.token}`;
      if (body !== undefined) headers["content-type"] = "application/json";
      return request(`${(await places()).url}${path}`, {
        method,
        headers,
        body,
        cache: "no-store",
        credentials: "omit",
        redirect: "error",
        referrerPolicy: "no-referrer",
        // The last mark before a click on the next page still arrives.
        keepalive: body !== undefined && body.length * 3 < OUTLIVES,
        signal: AbortSignal.timeout(PATIENCE),
      });
    };

    const readKnown = () => {
      known = new Set([...known, ...sentOf(grant.log)]);
    };
    const remember = (ids) => {
      readKnown();
      for (const id of ids) known.add(id);
      quietly(() => storage?.setItem(sentKey(grant.log), JSON.stringify([...known])));
    };
    const unsent = () => (grant ? store.events().filter((event) => !known.has(event.id)) : []);

    // The next events that fit into one request.
    const next = () => {
      const bytes = new TextEncoder();
      const batch = [];
      let size = 0;
      for (const event of unsent()) {
        const length = bytes.encode(JSON.stringify(event)).length + 1;
        // One event over the limit is none that the other side would take.
        if (length > BATCH) remember([event.id]);
        else if (size + length > BATCH) break;
        else {
          batch.push(event);
          size += length;
        }
      }
      return batch;
    };

    const wait = (seconds) => {
      // A parallel request ended the session: there is nothing to wait for.
      if (!grant) return;
      set("waiting");
      if (timer !== null) return;
      timer = later(
        () => {
          timer = null;
          void flush();
        },
        Math.max(RETRY, (Number(seconds) || 0) * 1000),
      );
      // Node only: a test does not wait for it.
      timer?.unref?.();
    };

    const over = () => now() >= grant.until - MARGIN;

    // Returns true when the reply was good; else the session has another state now.
    const accepted = (reply) => {
      // A parallel request ended the session meanwhile: that stands, whatever this one was answered.
      if (!grant) return false;
      if (reply.ok) return true;
      if (reply.status === 401) {
        if (over()) set("expired");
        else end();
      } else if (reply.status === 429 || reply.status >= 500) wait(reply.headers.get("retry-after"));
      else set("refused");
      return false;
    };

    const work = async (asks) => {
      try {
        readKnown();
        let batch = next();
        // With nothing to send an empty log asks whether the learner is still signed in.
        for (let first = asks; first || batch.length > 0; first = false) {
          if (over()) return set("expired");
          const body = JSON.stringify({ format: "course-progress/2", events: batch });
          if (!accepted(await call("", "POST", body))) return undefined;
          remember(batch.map((event) => event.id));
          batch = next();
        }
        return set(over() ? "expired" : "on");
      } catch {
        // No network: the events stay in the log and go later. Each has an id, so none counts twice.
        return wait(0);
      }
    };

    // What this tab keeps while the learning system is asked; answers given meanwhile come along.
    const keepAsked = () => ask({ verifier, at: now(), events: early.events(), ...(lms && { lms }) });

    const flush = async (asks = false) => {
      if (verifier) keepAsked();
      if (!grant || state === "refused") return;
      if (running) {
        again = true;
        await running;
        return;
      }
      running = (async () => {
        await work(asks);
        while (again && grant && state === "on") {
          again = false;
          await work(false);
        }
        again = false;
      })();
      await running;
      running = null;
    };

    // What the learner did before, here or on another device.
    const fetchLog = async () => {
      try {
        const reply = await call("", "GET");
        if (!accepted(reply)) return;
        const log = await reply.json();
        // Signed out while the answer was read: `store` is the common log by now.
        if (!grant || !Array.isArray(log.events)) return;
        store.absorb(log.events);
        remember(log.events.map((event) => event?.id).filter((id) => typeof id === "string"));
      } catch {
        wait(0);
      }
    };

    // Go to the learning system with the challenge; it sends the browser back to this page with a code.
    const connect = async () => {
      // A browser has it only on https and on this computer.
      if (!digest) return alone("insecure");
      try {
        const { connect: there, lms: named } = await places();
        if (named && !consent(named)) return alone("none");
        const secret = randomName(32);
        const challenge = hex(new Uint8Array(await digest("SHA-256", new TextEncoder().encode(secret))));
        verifier = secret;
        if (!keepAsked()) throw new Error("the tab keeps nothing");
        go(`${there}#challenge=${challenge}&page=`);
        return undefined;
      } catch {
        verifier = null;
        return alone("none");
      }
    };

    const exchange = async () => {
      const given = code;
      code = null;
      try {
        const reply = await call("/token", "POST", JSON.stringify({ code: given, verifier: env.verifier }));
        const got = reply.ok ? await reply.json() : {};
        const made = { token: got.token, until: now() + got.expires_in * 1000, log: got.log, session: got.session };
        if (!isGrant(made)) throw new Error("no token");
        const home = homeOf(got.home, host.connect);
        return { ...made, ...(home && { home }), ...(host.lms && { lms: host.lms }) };
      } catch {
        return null;
      }
    };

    const begin = async () => {
      if (grant) return flush(true);
      if (env.connect) return connect();
      if (!code) return undefined;
      const made = await exchange();
      if (!made) return alone("none");
      grant = made;
      home = grant.home ?? null;
      keep(grant);
      quietly(() => storage?.setItem(ownerKey(grant.log), grant.session));
      quietly(() => storage?.removeItem(keptKey(grant.log)));
      store = named(nameOf(grant.log));
      store.absorb(early.events());
      set("on");
      await fetchLog();
      compared = true;
      if (grant) changed();
      return flush();
    };

    return {
      get store() {
        return store;
      },
      // opening, on, waiting, expired, ended, none (no access), insecure (no way to ask for one) or refused.
      state: () => state,
      live: () => grant !== null,
      unsent: () => unsent().length,
      home: () => home,
      removed: () => removed,
      begin,
      flush,
      // Somebody looks at the page again: ask, so that a sign-out meanwhile is seen.
      wake: () => flush(true),
      keep: () => keep(grant),
      // Take every mark back with an event, so that it is taken back on the other side too.
      unmark() {
        const done = new Map(store.blocks().map((event) => [event.block, event.done]));
        for (const [block, yes] of done) if (yes) store.mark(block, [], false);
      },
      // For the next page of the course in this tab. The token of a named instance goes to no storage.
      handover: () => (grant && !grant.lms ? { at: now(), grant } : null),
      instance: () => lms,
      others: () => ({ logs: others().length, unsent: others().reduce((sum, log) => sum + unsentOf(log), 0) }),
      keepOthers() {
        for (const log of others()) quietly(() => storage?.setItem(keptKey(log), "1"));
        left = null;
        shown();
      },
      strays: () => strays().length,
      // Move them to the learner's own log. The common one gives up only what that log really keeps.
      async adoptStrays() {
        const taken = strays();
        if (!taken.length) return;
        store.absorb(taken);
        const kept = new Set(named(nameOf(grant.log)).events().map((event) => event.id));
        const moved = new Set(taken.map((event) => event.id).filter((id) => kept.has(id)));
        // The log first: without it the marks of the first version are all there is.
        if (plain.remove(moved)) dropOld(moved);
        changed();
        await flush();
      },
      leaveStrays() {
        const ids = strays().map((event) => event.id);
        if (!ids.length) return;
        refused = new Set([...refused, ...ids]);
        const key = refusedKey(grant.log);
        quietly(() => storage?.setItem(key, JSON.stringify([...new Set([...idsAt(key), ...ids])])));
        shown();
      },
      dropOthers() {
        for (const log of others()) forget(log);
        removed ||= left !== null;
        left = null;
        shown();
      },
    };
  };

  if (typeof module !== "undefined") module.exports = { createSession, instance, pageOf, savedNote, withMarker };
  if (typeof document === "undefined") return;

  const root = new URL(".", document.currentScript.src).href;
  const keep = (given) => {
    const { courseLive: _, ...others } = history.state ?? {};
    history.replaceState(given ? { ...others, courseLive: given } : others, "");
  };

  // What a learner may expect of the sending, in the progress box.
  const createNotes = (session) => {
    const box = document.getElementById("progress");
    const say = box.dataset;
    const told = [...document.querySelectorAll("[data-private]")].map((line) => [line, line.textContent]);
    const line = box.querySelector(".live");
    const text = document.createElement("span");
    const link = document.createElement("a");
    link.href = `#${markerFor(session.instance())}`;
    link.textContent = say.liveConnect;
    line.append(text, " ", link);

    const ask = (name, ...choices) => {
      const question = document.createElement("div");
      const asked = document.createElement("p");
      question.setAttribute("role", "group");
      question.setAttribute("aria-label", name);
      question.append(asked);
      for (const [label, act] of choices) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "ui-chip";
        button.textContent = label;
        button.addEventListener("click", () => {
          // The question goes away: the focus goes to the box.
          box.querySelector("summary").focus();
          void act();
        });
        question.append(button, " ");
      }
      question.hidden = true;
      line.after(question);
      return { question, asked };
    };
    const others = ask(say.liveOthersName, [say.liveKeep, session.keepOthers], [say.liveDelete, session.dropOthers]);
    const strays = ask(say.liveStraysName, [say.liveAdopt, session.adoptStrays], [say.liveLeave, session.leaveStrays]);

    // On the page of a block: whether its done mark is in the account, and the way back to the learning system.
    const mark = document.getElementById("mark-done");
    const saved = document.createElement("p");
    saved.setAttribute("role", "status");
    const back = document.createElement("a");
    back.textContent = say.liveHome;
    if (mark) {
      const way = document.createElement("p");
      way.append(back);
      mark.after(saved, way);
    }

    // Written only on a change: it is read out, and a button in it may hold the focus.
    const write = (node, content) => {
      if (node.textContent !== content) node.textContent = content;
    };
    const beside = () => {
      if (!mark) return;
      const done = mark.querySelector("input").checked;
      const note = savedNote({ done, state: session.state(), unsent: session.unsent() });
      write(saved, note === "saved" ? say.liveSaved : note === "kept" ? say.liveKept : "");
      const home = session.home();
      back.hidden = !home;
      if (home) back.href = home;
    };
    // After course.js, which sets the box on the same events.
    for (const event of ["change", "course-marked", "course-progress"]) document.addEventListener(event, beside);
    return () => {
      beside();
      const state = session.state();
      for (const [node, before] of told) write(node, session.live() || state === "opening" ? say.liveAbout : before);
      const notes = {
        waiting: say.liveWaiting.replace("{count}", String(session.unsent())),
        expired: say.liveExpired,
        ended: session.removed() ? `${say.liveEnded} ${say.liveRemoved}` : say.liveEnded,
        none: say.liveNone,
        insecure: say.liveInsecure,
        refused: say.liveRefused,
      };
      write(text, notes[state] ?? "");
      link.hidden = !["expired", "ended", "none"].includes(state);
      const { logs, unsent } = session.others();
      others.question.hidden = !logs;
      if (logs) write(others.asked, (session.live() ? say.liveOthers : say.liveLeft).replace("{count}", String(unsent)));
      const count = session.strays();
      strays.question.hidden = !count;
      if (count) write(strays.asked, say.liveStrays.replace("{count}", String(count)));
    };
  };

  // For course_progress.js, which has the logs and took everything out of the address and the tab: `found` (a kind and
  // a value), the `next` access that the page before left, and what this tab had `asked` for.
  window.courseLive = {
    open({ found, next, asked, tab, keys }, logs) {
      const put = (key, value) => quietly(() => tab.setItem(key, JSON.stringify(value)) ?? true, false);
      const mine = found?.kind === "code" && isNew(asked, ASK_TIME, Date.now());
      const handed = isNew(next, HANDOVER_TIME, Date.now()) ? next.grant : history.state?.courseLive;
      const connects = found?.kind === "connect";
      const lms = (connects ? instance(found.value) : mine ? asked.lms : handed?.lms) ?? null;
      if (Array.isArray(asked?.events)) logs.early.absorb(asked.events);
      let notes = () => {};
      const session = createSession({
        ...logs,
        shown() {
          notes();
          logs.shown();
        },
        course: document.body.dataset.course,
        blocks: window.courseBlockNames,
        code: mine ? found.value : null,
        verifier: mine ? asked.verifier : null,
        connect: connects,
        grant: found ? null : handed,
        lms,
        consent(origin) {
          const key = `course-live-consent/${document.body.dataset.course}/${origin}`;
          if (quietly(() => logs.storage?.getItem(key)) === "yes") return true;
          if (!confirm(document.getElementById("progress").dataset.liveAsk.replace("{origin}", origin))) return false;
          quietly(() => logs.storage?.setItem(key, "yes"));
          return true;
        },
        keep,
        digest: crypto.subtle && ((name, bytes) => crypto.subtle.digest(name, bytes)),
        // The part of the page that was opened comes back with the code.
        ask: (kept) => put(keys.asked, { ...kept, rest: location.hash }),
        go: (there) => location.replace(there + encodeURIComponent(`${location.origin}${location.pathname}`)),
        request: (address, options) => fetch(address, options),
      });
      notes = createNotes(session);
      session.keep();
      const ready = session.begin();

      // The next page takes it out at once; it does not wait here when no page came.
      const handOver = () => {
        const given = session.handover();
        if (!given || !put(keys.next, given)) return false;
        setTimeout(() => quietly(() => tab.removeItem(keys.next)), HANDOVER_TIME);
        return true;
      };
      // On the window, after every script of the page: a click that opened a panel is no way out. It also covers the
      // links that a script adds later.
      const follow = (event) => {
        const link = event.target.closest?.("a[href]");
        if (!link || event.defaultPrevented || event.button > 1 || event.altKey || link.hasAttribute("download")) return;
        const there = pageOf(link, document.baseURI, root);
        if (!there || there.split("#")[0] === location.href.split("#")[0]) return;
        const opening = session.state() === "opening";
        if (!opening && !session.live()) return;
        const target = link.getAttribute("target") ?? "";
        const stays =
          !event.button && !event.ctrlKey && !event.metaKey && !event.shiftKey && ["", "_self"].includes(target);
        if (stays && opening && !connects) {
          // The code is on its way, and works once: go when the token is here.
          event.preventDefault();
          void ready.finally(() => location.assign(!session.live() || handOver() ? there : withMarker(there, lms)));
          return;
        }
        if (stays && !opening && handOver()) return;
        // Another tab asks for its own access. The browser reads the address after this event; then the link is as it was.
        const before = link.getAttribute("href");
        link.setAttribute("href", withMarker(there, lms));
        setTimeout(() => link.setAttribute("href", before));
      };
      window.addEventListener("click", follow);
      window.addEventListener("auxclick", follow);
      // A step inside the page makes a history entry of its own.
      window.addEventListener("hashchange", session.keep);
      window.addEventListener("online", () => void session.flush());
      window.addEventListener("pageshow", (event) => event.persisted && void session.wake());
      document.addEventListener("visibilitychange", () => document.visibilityState === "visible" && void session.wake());
      return session;
    },
  };
})();
