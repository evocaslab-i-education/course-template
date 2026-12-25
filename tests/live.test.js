// Live progress (course_live.js): what is sent, when, with which access, and what stays in the browser.
// Run by tests/test_course_progress.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const tools = path.join(__dirname, "..", "template", "tools");
const live = require(path.join(tools, "course_live.js"));
const { createStore, memory, split } = require(path.join(tools, "course_progress.js"));

const START = Date.parse("2026-12-25T10:00:00Z");
const API = "https://lms.example.org/live";
const TOKEN = "t".repeat(64);
const COMMON = "course-progress/2";
const answer = { type: "answer", q: "demo/one#q", rev: 1, result: "right" };

// The other side: codes that work once, one log per enrolment, and switches for what goes wrong.
const server = () => {
  const self = {
    calls: [],
    codes: { good: "ann" },
    logs: {},
    offline: false,
    signedOut: false,
    status: null,
    where: { format: "course-live/1", url: API },
  };
  const reply = (status, body, headers = {}) => new Response(JSON.stringify(body), { status, headers });
  self.request = async (address, options = {}) => {
    self.calls.push({ address, ...options });
    if (self.offline) throw new TypeError("Failed to fetch");
    if (address === "/-/live.json") return self.where ? reply(200, self.where) : reply(404, {});
    if (self.status) return reply(self.status, {}, { "retry-after": "120" });
    if (address === `${API}/token`) {
      const { code } = JSON.parse(options.body);
      const log = self.codes[code];
      delete self.codes[code];
      return log ? reply(200, { token: `${log}-${TOKEN}`, expires_in: 3600, log }) : reply(401, {});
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
    assert.strictEqual(page.carry("https://c.example/demo/a.html"), null);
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
  page.carry("https://c.example/demo/a.html");
  assert.ok(home.keys().length > 0);
  for (const text of [home.all(), home.keys().join("\n")]) {
    assert.ok(!text.includes(TOKEN));
    assert.ok(!text.includes("good"));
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
    (host) => void (host.where = { format: "course-live/1", url: "javascript:alert(1)" }),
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

test("another learner on the same computer inherits nothing", async () => {
  const host = server();
  host.codes.next = "bob";
  const { home, page } = await opened(host);
  page.store.mark("demo/one", [], true);
  await page.flush();
  const second = await opened(host, home, "next");
  assert.deepStrictEqual(second.page.store.events(), []);
  assert.deepStrictEqual(host.sent("bob"), []);
  assert.ok(!home.all().includes("demo/one"), "the first learner's answers are gone from the browser");
  assert.ok(!home.keys().some((key) => key.includes("ann")));
});

test("what an old tab wrote after its learner had left goes too", async () => {
  const host = server();
  Object.assign(host.codes, { next: "bob", last: "cat" });
  const { home, page } = await opened(host);
  await opened(host, home, "next");
  page.store.mark("demo/late", [], true);
  assert.ok(home.all().includes("demo/late"));
  await opened(host, home, "last");
  assert.ok(!home.all().includes("demo/late"));
});

test("a sign-out clears the learner's log and ends the session",async () => {
  const host = server();
  const { home, page } = await opened(host);
  page.store.mark("demo/one", [], true);
  await page.flush();
  host.signedOut = true;
  home.pass(60 * 1000);
  await page.wake();
  assert.strictEqual(page.state(), "ended");
  assert.strictEqual(page.live(), false);
  assert.deepStrictEqual(home.keys(), []);
  assert.strictEqual(page.kept.at(-1), null, "a reload does not find the token");
  assert.deepStrictEqual(page.store.events(), []);
});

test("an old page does not clear the log of a later session", async () => {
  const host = server();
  host.codes.again = "ann";
  const { home, page } = await opened(host);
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
  page.store.unmark();
  await page.flush();
  assert.strictEqual(page.store.marks()(["demo/one"]), false);
  assert.strictEqual(host.sent("ann").length, 4);
  assert.strictEqual(host.sent("ann").at(-1).done, false);
});

test("the next page of the course takes the access along, once and soon", async () => {
  const host = server();
  const { home, page } = await opened(host);
  const carry = () => split(new URL(page.carry("https://c.example/demo/a.html#part")).hash);
  const first = carry();
  assert.strictEqual(first.kind, "live");
  assert.strictEqual(first.rest, "#part");
  const grant = live.unpack(first.value, home.storage, home.now());
  assert.deepStrictEqual(grant, page.kept.at(-1));
  assert.strictEqual(live.unpack(first.value, home.storage, home.now()), null, "a pass works once");

  const next = home.open({ grant });
  next.store.mark("demo/one", [], true);
  await next.begin();
  assert.strictEqual(host.sent("ann").length, 1);

  const late = carry();
  home.pass(2 * 60 * 1000);
  assert.strictEqual(live.unpack(late.value, home.storage, home.now()), null);
  assert.ok(!home.keys().some((key) => key.startsWith("course-live-pass/")), "and is not left behind");
  // Two links opened one after the other both work.
  const [a, b] = [carry(), carry()];
  assert.ok(live.unpack(b.value, home.storage, home.now()));
  assert.ok(live.unpack(a.value, home.storage, home.now()));
});

test("a link from elsewhere cannot hand over an access", () => {
  const storage = memory();
  const until = START + 3600 * 1000;
  for (const value of [`${TOKEN}.${until}.eve.s`, `${TOKEN}.${until}.eve.s.guess`, "", "....", `${TOKEN}`]) {
    assert.strictEqual(live.unpack(value, storage, START), null, value);
  }
});

test("only our part of a fragment is taken", () => {
  assert.deepStrictEqual(split("#lms-code=ab12"), { rest: "", kind: "code", value: "ab12" });
  assert.deepStrictEqual(split("#part-2&lms-code=ab12"), { rest: "#part-2", kind: "code", value: "ab12" });
  for (const hash of ["", "#part", "#xlms-code=a", "#lms-other=a"]) assert.strictEqual(split(hash), null, hash);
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
