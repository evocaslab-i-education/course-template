// Live progress (course_live.js): what is sent, when, with which access, and what stays in the browser.
// Run by tests/test_course_progress.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const { createHash } = require("node:crypto");
const tools = path.join(__dirname, "..", "template", "tools");
const live = require(path.join(tools, "course_live.js"));
const { createStore, memory, split } = require(path.join(tools, "course_progress.js"));

const START = Date.parse("2026-12-25T10:00:00Z");
const API = "https://lms.example.org/live";
const CONNECT = "https://lms.example.org/connect";
const TOKEN = "t".repeat(64);
const SECRET = "secret-of-this-tab";
const COMMON = "course-progress/2";
const answer = { type: "answer", q: "demo/one#q", rev: 1, result: "right" };

// The other side: codes that work once and only with their secret, one log per enrolment, and switches for what goes wrong.
const server = () => {
  const self = {
    calls: [],
    codes: { good: "ann" },
    logs: {},
    signIn: "first",
    offline: false,
    signedOut: false,
    status: null,
    where: { format: "course-live/1", url: API, connect: CONNECT },
    challenge: createHash("sha256").update(SECRET).digest("hex"),
  };
  const reply = (status, body, headers = {}) => new Response(JSON.stringify(body), { status, headers });
  self.request = async (address, options = {}) => {
    self.calls.push({ address, ...options });
    if (self.offline) throw new TypeError("Failed to fetch");
    if (address === "/-/live.json") return self.where ? reply(200, self.where) : reply(404, {});
    if (self.status) return reply(self.status, {}, { "retry-after": "120" });
    if (address === `${API}/token`) {
      const { code, verifier } = JSON.parse(options.body);
      const proved = createHash("sha256").update(String(verifier)).digest("hex") === self.challenge;
      const log = proved ? self.codes[code] : undefined;
      delete self.codes[code];
      return log ? reply(200, { token: `${log}-${TOKEN}`, expires_in: 3600, log, session: self.signIn }) : reply(401, {});
    }
    const log = options.headers.authorization.slice("Bearer ".length).split("-")[0];
    if (self.signedOut) return reply(401, {});
    const events = (self.logs[log] ??= new Map());
    if (options.method === "GET") return reply(200, { format: COMMON, events: [...events.values()] });
    let added = 0;
    for (const event of JSON.parse(options.body).events) {
      if (!events.has(event.id)) added += 1;
      events.set(event.id, event);
    }
    return reply(200, { added });
  };
  self.sent = (log) => [...(self.logs[log]?.values() ?? [])];
  self.posts = () => self.calls.filter((call) => call.address === API && call.method === "POST");
  return self;
};

// One browser: its storage outlives the pages that `open` makes.
const browser = (host, storage = memory()) => {
  let time = START;
  const clock = () => new Date(time);
  const timers = [];
  return {
    storage,
    timers,
    pass: (ms) => {
      time += ms;
    },
    now: () => time,
    keys: () => Array.from({ length: storage.length }, (_, index) => storage.key(index)),
    all: () => Array.from({ length: storage.length }, (_, index) => storage.getItem(storage.key(index))).join("\n"),
    open(given = {}) {
      const kept = [];
      const session = live.createSession({
        course: "demo",
        storage,
        plain: createStore(storage, clock),
        named: (name) => createStore(storage, clock, name),
        early: createStore(memory(), clock),
        request: host.request,
        now: () => time,
        later: (run, ms) => timers.push({ run, ms }),
        keep: (grant) => kept.push(grant),
        verifier: SECRET,
        ...given,
      });
      return Object.assign(session, { kept });
    },
  };
};

const opened = async (host, home = browser(host), code = "good") => {
  const page = home.open({ code });
  await page.begin();
  return { home, page };
};

test("without a valid access nothing is asked and the log is the common one", async () => {
  for (const grant of [undefined, null, {}, { token: "a b", until: START, log: "ann", session: "s" }]) {
    const host = server();
    const home = browser(host);
    const page = home.open({ grant });
    await page.begin();
    page.store.add(answer);
    await page.flush(true);
    await page.wake();
    assert.deepStrictEqual(host.calls, []);
    assert.deepStrictEqual(home.keys(), [COMMON]);
    assert.strictEqual(page.state(), "none");
    assert.strictEqual(page.handover(), null);
  }
});

test("a finished block is sent by itself, and once", async () => {
  const host = server();
  const { page } = await opened(host);
  assert.strictEqual(page.state(), "on");
  page.store.mark("demo/one", [], true);
  await page.flush();
  assert.deepStrictEqual(host.sent("ann").map((event) => event.block), ["demo/one"]);
  const { length } = host.posts();
  await page.flush();
  assert.strictEqual(host.posts().length, length, "nothing new, nothing sent");
  assert.strictEqual(page.unsent(), 0);
});

test("every request goes without cookies, and only the token opens the log", async () => {
  const host = server();
  const { page } = await opened(host);
  page.store.add(answer);
  await page.flush();
  assert.ok(host.calls.length >= 4);
  for (const call of host.calls) assert.strictEqual(call.credentials, "omit", call.address);
  const [, exchange, ...rest] = host.calls;
  assert.strictEqual(exchange.headers.authorization, undefined);
  for (const call of rest) {
    assert.strictEqual(call.headers.authorization, `Bearer ann-${TOKEN}`);
    assert.strictEqual(call.redirect, "error");
    assert.strictEqual(call.referrerPolicy, "no-referrer");
  }
});

test("the token and the code are never stored", async () => {
  const host = server();
  const { home, page } = await opened(host);
  page.store.add(answer);
  await page.flush();
  assert.ok(home.keys().length > 0);
  for (const text of [home.all(), home.keys().join("\n")]) {
    assert.ok(!text.includes(TOKEN));
    assert.ok(!text.includes("good"));
    assert.ok(!text.includes(SECRET));
  }
});

test("what was done while the code is changed goes to the learner's own log", async () => {
  const host = server();
  const home = browser(host);
  const page = home.open({ code: "good" });
  page.store.mark("demo/early", [], true);
  assert.deepStrictEqual(home.keys(), [], "nobody knows yet whose it is");
  await page.begin();
  assert.deepStrictEqual(host.sent("ann").map((event) => event.block), ["demo/early"]);
  assert.strictEqual(home.storage.getItem(COMMON), null);
});

test("a used or refused code leaves the site as it is without one", async () => {
  for (const spoil of [
    (host) => void (host.codes = {}),
    (host) => void (host.offline = true),
    (host) => void (host.where = null),
    (host) => void (host.where = { ...host.where, url: "javascript:alert(1)" }),
    (host) => void (host.challenge = "of another tab"),
  ]) {
    const host = server();
    spoil(host);
    const home = browser(host);
    const page = home.open({ code: "good" });
    page.store.mark("demo/one", [], true);
    await page.begin();
    assert.strictEqual(page.state(), "none");
    assert.strictEqual(page.live(), false);
    assert.deepStrictEqual(home.keys(), [COMMON]);
    assert.strictEqual(page.store.marks()(["demo/one"]), true);
    assert.deepStrictEqual(host.posts(), []);
  }
});

test("the common log is neither shown nor sent in a live session", async () => {
  const host = server();
  const home = browser(host);
  home.open().store.mark("demo/somebody", [], true);
  home.storage.setItem("course-progress/1", JSON.stringify({ "demo/old": "done" }));
  const { page } = await opened(host, home);
  await page.flush(true);
  assert.deepStrictEqual(page.store.events(), []);
  assert.deepStrictEqual(host.sent("ann"), []);
  assert.strictEqual(home.open().store.marks()(["demo/somebody"]), true, "and it is still there");
});

test("a code that this tab did not ask for is not even tried", async () => {
  const host = server();
  const home = browser(host);
  home.open().store.mark("demo/mine", [], true);
  const page = home.open({ code: "good", verifier: undefined });
  page.store.mark("demo/one", [], true);
  await page.begin();
  await page.flush(true);
  assert.deepStrictEqual(host.calls, []);
  assert.strictEqual(page.state(), "none");
  assert.deepStrictEqual(home.keys(), [COMMON]);
  assert.strictEqual(page.store.marks()(["demo/mine"]), true, "the learner's own log is still there");
});

// A page that was opened with the marker: what it keeps in its tab, and where it goes.
const connecting = async (host, given = {}) => {
  const home = browser(host);
  const asked = [];
  const gone = [];
  const page = home.open({
    connect: true,
    digest: (name, bytes) => crypto.subtle.digest(name, bytes),
    ask: (kept) => asked.push(kept) > 0,
    go: (address) => gone.push(address),
    ...given,
  });
  page.store.mark("demo/early", [], true);
  await page.begin();
  return { home, page, asked, gone };
};

test("the page asks with a challenge, and its secret goes nowhere but into the tab", async () => {
  const host = server();
  const { home, page, asked, gone } = await connecting(host);
  assert.strictEqual(page.state(), "opening");
  const { verifier } = asked.at(-1);
  assert.match(verifier, /^[0-9a-f]{64}$/);
  const challenge = createHash("sha256").update(verifier).digest("hex");
  assert.deepStrictEqual(gone, [`${CONNECT}#challenge=${challenge}&page=`]);
  assert.deepStrictEqual(home.keys(), []);
  assert.deepStrictEqual(host.calls.map((call) => call.address), ["/-/live.json"]);
  // Answers given while the browser is on its way come along.
  page.store.mark("demo/late", [], true);
  await page.flush();
  assert.deepStrictEqual(asked.at(-1).events.map((event) => event.block).sort(), ["demo/early", "demo/late"]);
  assert.strictEqual(asked.at(-1).verifier, verifier);
  const other = await connecting(host);
  assert.notStrictEqual(other.asked[0].verifier, verifier);
});

test("without a safe way to ask the page stays unconnected and says why", async () => {
  const insecure = await connecting(server(), { digest: undefined });
  assert.strictEqual(insecure.page.state(), "insecure");
  assert.deepStrictEqual(insecure.gone, []);
  const away = server();
  away.where = { ...away.where, connect: "javascript:alert(1)" };
  for (const { page, home, gone } of [
    insecure,
    await connecting(away),
    await connecting(server(), { ask: () => false }),
  ]) {
    assert.notStrictEqual(page.state(), "opening");
    assert.deepStrictEqual(gone, []);
    assert.deepStrictEqual(home.keys(), [COMMON]);
    assert.strictEqual(page.store.marks()(["demo/early"]), true);
  }
});

test("another learner on the same computer inherits nothing, and nothing is deleted unasked", async () => {
  const host = server();
  host.codes.next = "bob";
  const { home, page } = await opened(host);
  page.store.mark("demo/one", [], true);
  await page.flush();
  host.offline = true;
  page.store.mark("demo/unsent", [], true);
  await page.flush();
  host.offline = false;
  const { page: second } = await opened(host, home, "next");
  assert.deepStrictEqual(second.store.events(), []);
  assert.deepStrictEqual(host.sent("bob"), []);
  assert.ok(home.all().includes("demo/unsent"), "still there");
  assert.deepStrictEqual(second.others(), { logs: 1, unsent: 1 });
  second.dropOthers();
  assert.deepStrictEqual(second.others(), { logs: 0, unsent: 0 });
  assert.ok(!home.keys().some((key) => key.includes("ann")));
  assert.strictEqual(second.state(), "on");
});

test("a log that is kept separately waits for its learner, and is not asked about again", async () => {
  const host = server();
  Object.assign(host.codes, { next: "bob", again: "bob", back: "ann", last: "bob" });
  const { home, page } = await opened(host);
  host.offline = true;
  page.store.mark("demo/unsent", [], true);
  await page.flush();
  host.offline = false;
  (await opened(host, home, "next")).page.keepOthers();
  assert.strictEqual((await opened(host, home, "again")).page.others().logs, 0);
  const back = (await opened(host, home, "back")).page;
  assert.deepStrictEqual(host.sent("ann").map((event) => event.block), ["demo/unsent"]);
  assert.strictEqual(back.others().logs, 1, "now about the other one");
  assert.strictEqual((await opened(host, home, "last")).page.others().logs, 1, "and the choice was for that time");
});

test("a sign-out keeps unsent answers until the learner decides", async () => {
  for (const drop of [true, false]) {
    const host = server();
    const { home, page } = await opened(host);
    host.signedOut = true;
    page.store.mark("demo/unsent", [], true);
    await page.flush();
    assert.strictEqual(page.state(), "ended");
    assert.strictEqual(page.removed(), false);
    assert.deepStrictEqual(page.others(), { logs: 1, unsent: 1 });
    assert.deepStrictEqual(page.store.events(), [], "not shown to the next person");
    if (drop) page.dropOthers();
    else page.keepOthers();
    assert.strictEqual(page.others().logs, 0);
    assert.strictEqual(page.removed(), drop);
    assert.strictEqual(home.all().includes("demo/unsent"), !drop);
  }
});

// Ann signs out, goes on in the same browser and signs in again.
const afterSignOut = async () => {
  const host = server();
  host.codes.again = "ann";
  const { home, page } = await opened(host);
  host.signedOut = true;
  await page.wake();
  assert.strictEqual(page.state(), "ended");
  page.store.mark("demo/alone", [], true);
  page.store.add({ ...answer, q: "demo/alone#q" });
  page.store.mark("other/course", [], true);
  assert.deepStrictEqual(page.strays(), 0, "nobody to give them to");
  host.signedOut = false;
  host.signIn = "second";
  return { host, home, page: (await opened(host, home, "again")).page };
};
const blocksOf = (events) => events.map((event) => event.block ?? event.q).sort();

test("what was done after a sign-out is offered to the next sign-in, and goes to the account on a yes", async () => {
  const { host, home, page } = await afterSignOut();
  assert.strictEqual(page.strays(), 2, "those of this course only");
  assert.deepStrictEqual(host.sent("ann"), [], "never unasked: it may be another person's");
  assert.deepStrictEqual(page.store.events(), []);
  await page.adoptStrays();
  assert.deepStrictEqual(blocksOf(host.sent("ann")), ["demo/alone", "demo/alone#q"]);
  assert.strictEqual(page.store.marks()(["demo/alone"]), true);
  assert.strictEqual(page.strays(), 0);
  assert.deepStrictEqual(blocksOf(home.open().store.events()), ["other/course"], "the next person does not see them");
});

test("offered answers wait in the learner's own log when there is no network", async () => {
  const { host, home, page } = await afterSignOut();
  host.offline = true;
  await page.adoptStrays();
  assert.strictEqual(page.state(), "waiting");
  assert.strictEqual(page.unsent(), 2);
  host.offline = false;
  host.codes.third = "ann";
  await opened(host, home, "third");
  assert.deepStrictEqual(blocksOf(host.sent("ann")), ["demo/alone", "demo/alone#q"]);
});

test("a no leaves the answers where they are, and asks again only about new ones", async () => {
  const { host, home, page } = await afterSignOut();
  page.leaveStrays();
  assert.strictEqual(page.strays(), 0);
  host.codes.third = "ann";
  host.codes.bob = "bob";
  const plain = home.open();
  assert.strictEqual(plain.store.events().length, 3, "nothing is deleted");
  assert.strictEqual((await opened(host, home, "third")).page.strays(), 0);
  plain.store.mark("demo/new", [], true);
  assert.strictEqual((await opened(host, home, "bob")).page.strays(), 3, "somebody else is asked for themselves");
  host.codes.fourth = "ann";
  assert.strictEqual((await opened(host, home, "fourth")).page.strays(), 1);
  assert.deepStrictEqual(host.sent("ann"), []);
});

test("answers under the names of a site's blocks are of its course, also from another course and from the first version", async () => {
  const host = server();
  const home = browser(host);
  home.open().store.mark("shared/block", [], true);
  home.storage.setItem("course-progress/1", JSON.stringify({ "demo/old": "done", "other/old": "done" }));
  const page = home.open({ code: "good", blocks: ["demo/one", "demo/old", "shared/block"] });
  await page.begin();
  assert.strictEqual(page.strays(), 2);
  await page.adoptStrays();
  assert.deepStrictEqual(blocksOf(host.sent("ann")), ["demo/old", "shared/block"]);
  assert.deepStrictEqual(blocksOf(home.open().store.events()), ["other/old"]);
});

test("nothing leaves the common log when the browser stores nothing more", async () => {
  const { host, home, page } = await afterSignOut();
  const { setItem } = home.storage;
  home.storage.setItem = () => {
    throw new Error("full");
  };
  await page.adoptStrays();
  home.storage.setItem = setItem;
  assert.deepStrictEqual(blocksOf(host.sent("ann")), ["demo/alone", "demo/alone#q"]);
  assert.strictEqual(home.open().store.events().length, 3);
});

test("a sign-out clears a log that was sent, as soon as somebody looks at the page", async () => {
  const host = server();
  const { home, page } = await opened(host);
  page.store.mark("demo/one", [], true);
  await page.flush();
  host.signedOut = true;
  await page.wake();
  assert.strictEqual(page.state(), "ended");
  assert.strictEqual(page.live(), false);
  assert.strictEqual(page.removed(), true);
  assert.deepStrictEqual(home.keys(), []);
  assert.strictEqual(page.kept.at(-1), null, "a reload does not find the token");
  assert.deepStrictEqual(page.store.events(), []);
});

test("a sign-out clears the log also when a second tab was opened and closed", async () => {
  const host = server();
  host.codes.again = "ann";
  const { home, page } = await opened(host);
  await opened(host, home, "again");
  page.store.mark("demo/one", [], true);
  await page.flush();
  host.signedOut = true;
  await page.wake();
  assert.strictEqual(page.removed(), true);
  assert.deepStrictEqual(home.keys(), []);
});

test("an old page does not clear the log of a later session", async () => {
  const host = server();
  host.codes.again = "ann";
  const { home, page } = await opened(host);
  host.signIn = "second";
  const later = (await opened(host, home, "again")).page;
  host.offline = true;
  later.store.mark("demo/one", [], true);
  await later.flush();
  host.offline = false;
  host.signedOut = true;
  await page.flush(true);
  assert.strictEqual(page.state(), "ended");
  assert.strictEqual(later.unsent(), 1, "still there to be sent");
});

// A page whose reading of the log waits at `step` until `release`, so that something else can happen meanwhile.
const reading = async (host, step) => {
  const home = browser(host);
  let release;
  const held = new Promise((resolve) => (release = resolve));
  let reached;
  const waiting = new Promise((resolve) => (reached = resolve));
  const pause = async () => {
    reached();
    await held;
  };
  const request = async (address, options) => {
    const reply = await host.request(address, options);
    if (address !== API || options.method !== "GET") return reply;
    if (step === "answer") {
      await pause();
      return reply;
    }
    const json = async () => {
      const body = await reply.json();
      await pause();
      return body;
    };
    return { ok: reply.ok, status: reply.status, headers: reply.headers, json };
  };
  const page = home.open({ code: "good", request });
  const begun = page.begin();
  await waiting;
  return { home, page, release, begun };
};

test("a sign-out seen while the log is read leaves nothing of it in the common log", async () => {
  const host = server();
  const day = "2026-12-24";
  const mark = { id: "x", at: `${day}T10:00:00Z`, day, type: "block", block: "demo/one", done: true };
  host.logs.ann = new Map([["x", mark]]);
  const { home, page, release, begun } = await reading(host, "body");
  host.signedOut = true;
  await page.wake();
  release();
  await begun;
  assert.deepStrictEqual(page.store.events(), [], "not shown to the next person");
  assert.ok(!home.all().includes("demo/one"), home.all());
  assert.strictEqual(page.state(), "ended");
});

test("an answer that comes after the session ended still says signed out", async () => {
  for (const late of ["refusal", "success"]) {
    const host = server();
    host.signedOut = late === "refusal";
    const { page, release, begun } = await reading(host, "answer");
    host.signedOut = true;
    await page.wake();
    release();
    await begun;
    assert.strictEqual(page.state(), "ended", late);
  }
});

test("the end of the token's time keeps the log for the next opening", async () => {
  const host = server();
  host.codes.again = "ann";
  const { home, page } = await opened(host);
  home.pass(3600 * 1000);
  host.signedOut = true;
  page.store.mark("demo/late", [], true);
  const { length } = host.calls;
  await page.flush();
  assert.strictEqual(page.state(), "expired");
  assert.strictEqual(host.calls.length, length, "an ended token is not even tried");
  host.signedOut = false;
  await opened(host, home, "again");
  assert.deepStrictEqual(host.sent("ann").map((event) => event.block), ["demo/late"]);
});

test("beside the done mark the page says where the mark is", () => {
  const says = (done, state, unsent) => live.savedNote({ done, state, unsent });
  assert.strictEqual(says(true, "on", 0), "saved");
  assert.strictEqual(says(true, "on", 1), "", "on its way");
  assert.strictEqual(says(true, "opening", 0), "");
  assert.strictEqual(says(true, "waiting", 0), "saved", "only the question whether anything is new failed");
  for (const state of ["waiting", "expired", "refused"]) assert.strictEqual(says(true, state, 2), "kept", state);
  for (const state of ["ended", "none", "insecure"]) assert.strictEqual(says(true, state, 0), "kept", state);
  for (const state of ["on", "waiting", "ended"]) assert.strictEqual(says(false, state, 0), "", state);
});

test("the way back is an address of the learning system itself, and optional", async () => {
  const home = "https://lms.example.org/courses/1";
  for (const [given, expected] of [
    [home, home],
    [undefined, null],
    ["https://evil.example/", null],
    ["javascript:alert(1)", null],
    [7, null],
  ]) {
    const host = server();
    const { request } = host;
    host.request = async (address, options) => {
      const reply = await request(address, options);
      if (address !== `${API}/token`) return reply;
      return new Response(JSON.stringify({ ...(await reply.json()), home: given }), { status: reply.status });
    };
    const { home: tab, page } = await opened(host);
    assert.strictEqual(page.state(), "on");
    assert.strictEqual(page.home(), expected);
    const next = tab.open({ grant: page.handover().grant });
    assert.strictEqual(next.home(), expected, "the next page has it too");
  }
});

test("offline events go later, without duplicates", async () => {
  const host = server();
  const { home, page } = await opened(host);
  host.offline = true;
  page.store.mark("demo/one", [], true);
  await page.flush();
  page.store.mark("demo/two", [], true);
  await page.flush();
  assert.strictEqual(page.state(), "waiting");
  assert.strictEqual(page.unsent(), 2);
  assert.strictEqual(home.timers.length, 1, "one timer, however many failures");
  host.offline = false;
  home.timers[0].run();
  await page.flush();
  assert.strictEqual(page.state(), "on");
  assert.deepStrictEqual(host.sent("ann").map((event) => event.block).sort(), ["demo/one", "demo/two"]);

  // The answer to a request was lost: the same events with the same ids go again.
  const { request } = host;
  const second = home.open({
    grant: page.kept.at(-1),
    request: async (address, options) => {
      await request(address, options);
      if (address === API) throw new TypeError("Failed to fetch");
      return request(address, options);
    },
  });
  second.store.mark("demo/three", [], true);
  await second.flush();
  assert.strictEqual(second.unsent(), 1);
  const third = home.open({ grant: page.kept.at(-1) });
  await third.begin();
  assert.strictEqual(third.unsent(), 0);
  assert.strictEqual(host.sent("ann").length, 3);
});

test("a limit makes the site wait as long as it is told", async () => {
  const host = server();
  const { home, page } = await opened(host);
  host.status = 429;
  page.store.add(answer);
  await page.flush();
  assert.strictEqual(page.state(), "waiting");
  assert.strictEqual(home.timers[0].ms, 120 * 1000);
});

test("a refusal stops the sending and keeps the answers", async () => {
  const host = server();
  const { page } = await opened(host);
  host.status = 409;
  page.store.add(answer);
  await page.flush();
  assert.strictEqual(page.state(), "refused");
  const { length } = host.calls;
  await page.flush();
  assert.strictEqual(host.calls.length, length);
  assert.strictEqual(page.store.history().length, 1);
});

test("a long log goes in parts under the limit of a request", async () => {
  const host = server();
  const { page } = await opened(host);
  const events = Array.from({ length: 3000 }, (_, index) => ({
    id: `e${index}`,
    at: "2026-12-25T09:00:00Z",
    day: "2026-12-25",
    type: "note",
    text: "ї".repeat(60),
  }));
  page.store.absorb(events);
  await page.flush();
  assert.strictEqual(host.sent("ann").length, 3000);
  const sizes = host.posts().map((call) => Buffer.byteLength(call.body));
  assert.ok(sizes.length > 1);
  assert.ok(Math.max(...sizes) < 256 * 1024, String(sizes));
  assert.ok(host.posts().every((call) => !call.keepalive || Buffer.byteLength(call.body) < 64 * 1024));
});

test("the learner's progress from another device is shown", async () => {
  const host = server();
  const day = "2026-12-24";
  const mark = { id: "x", at: `${day}T10:00:00Z`, day, type: "block", block: "demo/one", done: true };
  host.logs.ann = new Map([["x", mark], ["bad", { id: "bad", at: "soon", type: "block" }]]);
  const { page } = await opened(host);
  assert.strictEqual(page.store.marks()(["demo/one"]), true);
  assert.deepStrictEqual(page.store.events().map((event) => event.id), ["x"]);
  assert.deepStrictEqual(host.posts(), [], "it is not sent back");
});

test("clearing takes the marks back on the other side too", async () => {
  const host = server();
  const { page } = await opened(host);
  page.store.mark("demo/one", [], true);
  page.store.mark("demo/two", [], true);
  page.store.mark("demo/two", [], false);
  page.unmark();
  await page.flush();
  assert.strictEqual(page.store.marks()(["demo/one"]), false);
  assert.strictEqual(host.sent("ann").length, 4);
  assert.strictEqual(host.sent("ann").at(-1).done, false);
});

test("the next page of the course takes the access along", async () => {
  const host = server();
  const { home, page } = await opened(host);
  const { at, grant } = page.handover();
  assert.strictEqual(at, home.now());
  assert.deepStrictEqual(grant, page.kept.at(-1));
  const next = home.open({ grant });
  next.store.mark("demo/one", [], true);
  await next.begin();
  assert.strictEqual(host.sent("ann").length, 1);
});

test("a link in a drawing is followed like any other", () => {
  const root = "https://c.example/demo/";
  const base = `${root}tree.en.html`;
  // As a browser has them: `href` of an SVG link is an object.
  const plain = (href) => ({ href: new URL(href, base).href, getAttribute: () => href });
  const drawn = (href) => ({ href: { baseVal: href, animVal: href }, getAttribute: () => href });
  for (const link of [plain, drawn]) {
    assert.strictEqual(live.pageOf(link("blocks/one/en.html#part"), base, root), `${root}blocks/one/en.html#part`);
    for (const href of ["offline.zip", "../other/a.html", "https://evil.example/demo/a.html", "https://["]) {
      if (link === plain && href === "https://[") continue;
      assert.strictEqual(live.pageOf(link(href), base, root), null, href);
    }
  }
  assert.strictEqual(live.withMarker(`${root}a.html`), `${root}a.html#lms-connect`);
  assert.deepStrictEqual(split(new URL(live.withMarker(`${root}a.html#part`)).hash), {
    rest: "#part",
    kind: "connect",
    value: "",
  });
});

test("only our part of a fragment is taken", () => {
  assert.deepStrictEqual(split("#lms-code=ab12"), { rest: "", kind: "code", value: "ab12" });
  assert.deepStrictEqual(split("#part-2&lms-code=ab12"), { rest: "#part-2", kind: "code", value: "ab12" });
  assert.deepStrictEqual(split("#lms-connect"), { rest: "", kind: "connect", value: "" });
  for (const hash of ["", "#part", "#xlms-code=a", "#lms-other=a", "#lms-live=a"]) {
    assert.strictEqual(split(hash), null, hash);
  }
});

test("the version of a finished block goes along", async () => {
  const host = server();
  const { page } = await opened(host);
  page.store.mark("demo/one", [], true, 3);
  page.store.mark("demo/one", [], false, 3);
  await page.flush();
  assert.deepStrictEqual(host.sent("ann").map((event) => event.version), [3, undefined]);
});

test("a browser that stores nothing still sends", async () => {
  const host = server();
  for (const storage of [null, { ...memory(), length: 0, setItem: () => { throw new Error("full"); } }]) {
    host.codes.good = "ann";
    const page = browser(host, storage ?? memory()).open({
      code: "good",
      storage,
      plain: createStore(storage),
      named: (name) => createStore(storage, undefined, name),
    });
    await page.begin();
    page.store.mark("demo/one", [], true);
    await page.flush();
    assert.strictEqual(page.unsent(), 0);
  }
  assert.strictEqual(host.sent("ann").length, 2);
});

const LMS = "https://learn.example.org";

test("a course hosted elsewhere asks the instance of the link, only after the learner agreed", async () => {
  const host = server();
  host.where = null;
  const { page, gone } = await connecting(host, { lms: LMS, consent: (origin) => origin === LMS });
  assert.strictEqual(page.state(), "opening");
  assert.ok(gone[0].startsWith(`${LMS}/connect#challenge=`), gone[0]);
  const refused = await connecting(host, { lms: LMS, consent: () => false });
  assert.strictEqual(refused.page.state(), "none");
  assert.deepStrictEqual(refused.gone, []);
});

test("a host with its own places ignores the instance of a link", async () => {
  const { gone } = await connecting(server(), { lms: LMS, consent: () => true });
  assert.ok(gone[0].startsWith(`${CONNECT}#`), gone[0]);
});

test("the token of a named instance is not handed to the next page through storage", () => {
  const grant = { token: "t", log: "ann", session: "s", until: START + 3600 * 1000 };
  const away = browser(server()).open({ grant: { ...grant, lms: LMS } });
  assert.strictEqual(away.handover(), null);
  assert.strictEqual(away.instance(), LMS);
  assert.ok(browser(server()).open({ grant }).handover());
});

test("only an origin over https, or on this computer, names an instance", () => {
  for (const good of [LMS, "http://localhost:8080", "http://127.0.0.1:8080"]) {
    assert.strictEqual(live.instance(encodeURIComponent(good)), good);
  }
  for (const bad of ["http://learn.example.org", `${LMS}/path`, "javascript:alert(1)", "%", undefined]) {
    assert.strictEqual(live.instance(bad), null, String(bad));
  }
  const marked = live.withMarker("https://c.example.org/a.html", LMS);
  assert.deepStrictEqual(split(new URL(marked).hash), {
    rest: "",
    kind: "connect",
    value: encodeURIComponent(LMS),
  });
});
