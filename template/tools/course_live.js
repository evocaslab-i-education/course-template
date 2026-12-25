// Live progress: a learning system that hosts the site opens it with a one-time code, and the site sends the log there.
// Without a code in the address this file is not even loaded, and nothing is sent. The contract is in
// docs/tree-format.md of the template.
//
// All courses of one address share its storage, so a script of another course can read what is stored there. The token
// is never stored: it lives in this page and in the state of its history entry, and goes to the next page of the course
// in the fragment of the clicked link, which that page removes at once.
"use strict";

(() => {
  const FORMAT = "course-live/1";
  const WHERE = "/-/live.json";
  const LOGS = "live/";
  const PASS = "course-live-pass/";
  // A link is followed at once; a pass that was not used by then is dropped.
  const PASS_TIME = 60 * 1000;
  // Under the 256 KiB that a request may have; a request that may outlive its page has less.
  const BATCH = 200 * 1000;
  const OUTLIVES = 60 * 1000;
  const RETRY = 30 * 1000;
  const PATIENCE = 15 * 1000;
  // A refusal this close to the end of the token is its end, not a sign-out.
  const MARGIN = 30 * 1000;
  const NAME = /^[\w-]{1,200}$/;

  const isName = (value) => typeof value === "string" && NAME.test(value);

  const tag = (href, kind, value) => `${href}${href.includes("#") ? "&" : "#"}lms-${kind}=${value}`;

  const isGrant = (grant) =>
    Boolean(grant) && [grant.token, grant.log, grant.session].every(isName) && Number.isFinite(grant.until);

  const randomName = () =>
    [...crypto.getRandomValues(new Uint8Array(16))].map((byte) => byte.toString(16).padStart(2, "0")).join("");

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
  // what was done before this file was here.
  // `keep` puts the grant where a reload of the page finds it; `changed` says that another log is shown now.
  const createSession = (env) => {
    const { course, storage, plain, named, early, request } = env;
    const { changed = () => {}, shown = () => {}, keep = () => {}, now = Date.now, later = setTimeout } = env;
    let code = env.code ?? null;
    let grant = isGrant(env.grant) ? env.grant : null;
    let url = null;
    let state;
    let known = new Set();
    let running = null;
    let again = false;
    let timer = null;
    let contact = 0;

    const nameOf = (log) => `${LOGS}${course}/${log}`;
    const sentKey = () => `course-live-sent/${course}/${grant.log}`;
    const ownerKey = (log) => `course-live-owner/${course}/${log}`;

    // Until the code is changed, answers are kept in memory: nobody knows yet whose they are.
    let store = grant ? named(nameOf(grant.log)) : code ? early : plain;
    if (store !== early) store.absorb(early.events());
    state = grant ? "on" : code ? "opening" : "none";

    const set = (next) => {
      state = next;
      shown();
    };

    const forget = (log) => {
      named(nameOf(log)).clear();
      for (const key of [`course-live-sent/${course}/${log}`, ownerKey(log)]) quietly(() => storage?.removeItem(key));
    };

    // The learner signed out, or may not take part any more: the next person here must not find the answers.
    // Unless they came back meanwhile: then the log belongs to the later session.
    const end = () => {
      const { log, session } = grant;
      if ([null, session].includes(quietly(() => storage?.getItem(ownerKey(log))))) forget(log);
      grant = null;
      keep(null);
      store = plain;
      set("ended");
      changed();
    };

    // The place comes from the host of the site, never from a link: a link must not name who gets the answers.
    const place = async () => {
      if (url) return url;
      const reply = await request(WHERE, { cache: "no-store", credentials: "omit", signal: AbortSignal.timeout(PATIENCE) });
      const found = reply.ok ? await reply.json() : null;
      if (found?.format !== FORMAT || !/^https?:$/.test(new URL(found.url).protocol)) throw new Error("no live progress");
      url = found.url;
      return url;
    };

    const call = async (path, method, body) => {
      const headers = {};
      if (grant) headers.authorization = `Bearer ${grant.token}`;
      if (body !== undefined) headers["content-type"] = "application/json";
      const reply = await request(`${await place()}${path}`, {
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
      contact = now();
      return reply;
    };

    const readKnown = () => {
      const saved = quietly(() => JSON.parse(storage?.getItem(sentKey())), []);
      if (Array.isArray(saved)) known = new Set([...known, ...saved]);
    };
    const remember = (ids) => {
      readKnown();
      for (const id of ids) known.add(id);
      quietly(() => storage?.setItem(sentKey(), JSON.stringify([...known])));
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
      if (reply.ok) return true;
      if (reply.status === 401) {
        if (over()) set("expired");
        else end();
      } else if (reply.status === 429 || reply.status >= 500) wait(reply.headers.get("retry-after"));
      else set("refused");
      return false;
    };

    const work = async (ask) => {
      try {
        readKnown();
        let batch = next();
        // With nothing to send an empty log asks whether the learner is still signed in.
        for (let first = ask; first || batch.length > 0; first = false) {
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

    const flush = async (ask = false) => {
      if (!grant || state === "refused") return;
      if (running) {
        again = true;
        await running;
        return;
      }
      running = (async () => {
        await work(ask);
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
        if (!Array.isArray(log.events)) return;
        store.absorb(log.events);
        remember(log.events.map((event) => event?.id).filter((id) => typeof id === "string"));
      } catch {
        wait(0);
      }
    };

    const exchange = async () => {
      const given = code;
      code = null;
      try {
        const reply = await call("/token", "POST", JSON.stringify({ code: given }));
        const got = reply.ok ? await reply.json() : {};
        const made = { token: got.token, until: now() + got.expires_in * 1000, log: got.log, session: randomName() };
        if (!isGrant(made)) throw new Error("no token");
        return made;
      } catch {
        return null;
      }
    };

    const begin = async () => {
      if (grant) return flush(true);
      if (!code) return undefined;
      const made = await exchange();
      if (!made) {
        // As without a code: the answers stay in this browser.
        plain.absorb(early.events());
        store = plain;
        set("none");
        changed();
        return undefined;
      }
      // One person at a time: the log of another enrolment in this course goes, also one without an owner, which a
      // tab that was still open wrote after its owner had left.
      for (const prefix of [ownerKey(""), `course-progress/2/${nameOf("")}`]) {
        for (const key of keysOf(storage, prefix)) {
          const log = key.slice(prefix.length);
          if (log !== made.log) forget(log);
        }
      }
      grant = made;
      keep(grant);
      quietly(() => storage?.setItem(ownerKey(grant.log), grant.session));
      store = named(nameOf(grant.log));
      store.absorb(early.events());
      set("on");
      await fetchLog();
      if (grant) changed();
      return flush();
    };

    return {
      get store() {
        return store;
      },
      // opening, on, waiting, expired, ended, none (no access for this code) or refused.
      state: () => state,
      live: () => grant !== null,
      unsent: () => unsent().length,
      begin,
      flush,
      wake: () => (now() - contact > RETRY ? flush(true) : flush()),
      keep: () => keep(grant),
      // The address `href` with what the next page needs, or null when there is nothing to carry.
      carry(href) {
        if (!grant || !storage) return null;
        // A link from elsewhere could carry somebody else's token: only a page of this address can leave a pass.
        const pass = randomName();
        if (quietly(() => storage.setItem(`${PASS}${pass}`, String(now())) ?? true) === null) return null;
        const { token, until, log, session } = grant;
        return tag(href, "live", [token, until, log, session, pass].join("."));
      },
    };
  };

  // The grant in a fragment, when its pass is there and new. A pass works once.
  const unpack = (value, storage, now = Date.now()) => {
    const [token, until, log, session, pass] = value.split(".");
    const left = isName(pass) ? quietly(() => storage?.getItem(`${PASS}${pass}`)) : null;
    for (const key of keysOf(storage, PASS)) {
      const old = now - Number(quietly(() => storage.getItem(key))) > PASS_TIME;
      if (old || key === `${PASS}${pass}`) quietly(() => storage.removeItem(key));
    }
    const grant = { token, until: Number(until), log, session };
    return left !== null && now - Number(left) <= PASS_TIME && isGrant(grant) ? grant : null;
  };

  if (typeof module !== "undefined") module.exports = { createSession, unpack };
  if (typeof document === "undefined") return;

  const root = new URL(".", document.currentScript.src).href;
  const keep = (given) => {
    const { courseLive: _, ...others } = history.state ?? {};
    history.replaceState(given ? { ...others, courseLive: given } : others, "");
  };

  // For course_progress.js, which has the logs, took `found` (a kind and a value) out of the address, and loads this
  // file only then or when the history entry has a grant.
  window.courseLive = {
    open(found, logs) {
      const { storage } = logs;
      const session = createSession({
        ...logs,
        course: document.body.dataset.course,
        code: found?.kind === "code" && isName(found.value) ? found.value : null,
        grant: found?.kind === "live" ? unpack(found.value, storage) : found ? null : history.state?.courseLive,
        keep,
        request: (address, options) => fetch(address, options),
      });
      session.keep();
      const ready = session.begin();
      const follow = (event) => {
        const link = event.target.closest?.("a[href]");
        if (!link || event.defaultPrevented || event.button > 1 || link.hasAttribute("download")) return;
        const [there] = link.href.split("#");
        // Only a page takes the access out of its address; a study pack or an archive would leave it there.
        if (!there.startsWith(root) || !/(?:\/|\.html)$/.test(there) || there === location.href.split("#")[0]) return;
        // The code is on its way: go when the token is here, else the next page would know nothing.
        if (session.state() === "opening") {
          if (event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
          event.preventDefault();
          void ready.finally(() => location.assign(session.carry(link.href) ?? link.href));
          return;
        }
        const before = link.getAttribute("href");
        const carried = session.carry(link.href);
        if (carried === null) return;
        // The browser reads the address after this event; then the link is as it was.
        link.href = carried;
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
