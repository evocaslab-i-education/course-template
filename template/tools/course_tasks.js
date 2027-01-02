/* Exercises answered on the page (format task/1, docs/tasks.md). `check` judges as `check_task` in
   course_tasks.py does: a test runs the same answers through both. No library, no network; drafts
   stay in this browser. */
(function () {
  "use strict";

  const FROM = "авекмнорстухі";
  const TO = "abekmhopctyxi";
  const SPACE = /[ \t\r\n\u00a0\u202f\u2009]+/g;

  function normal(value) {
    const text = String(value).normalize("NFC").replace(SPACE, " ").replace(/^ | $/g, "").toLowerCase();
    return [...text]
      .map((letter) => (FROM.includes(letter) ? TO[FROM.indexOf(letter)] : letter))
      .join("")
      .replace(/[’ʼ‘]/g, "'");
  }

  function whole(value) {
    const text = String(value).replace(SPACE, "");
    return /^-?[0-9]{1,9}$/.test(text) ? Number(text) : null;
  }

  function listed(value) {
    if (value === undefined || value === null) return [];
    return Array.isArray(value) ? value : [value];
  }

  function verdict(id, state, hint = "", why = "") {
    return { id, state, hint, why };
  }

  function quantity(value) {
    const text = String(value).normalize("NFC").replace(SPACE, " ").replace(/^ | $/g, "").replace("\u2212", "-");
    const found = /^([+-]?(?:[0-9]+(?: [0-9]{3})*(?:[.,][0-9]*)?|[.,][0-9]+)) ?([^0-9 ].*)?$/.exec(text);
    if (!found) return [null, ""];
    return [Number(found[1].replaceAll(" ", "").replace(",", ".")), normal(found[2] || "").replace(/\.+$/, "")];
  }

  /* As `readings` in course_number.py: `1,500` is one and a half, or fifteen hundred. */
  function readings(value) {
    const number = quantity(value)[0];
    if (number === null) return [];
    const text = String(value).replace(SPACE, " ").replace("\u2212", "-").replace(/^ /, "");
    const found = /^-?[1-9][0-9]{0,2},[0-9]{3}/.exec(text);
    return found ? [number, Number(found[0].replace(",", ""))] : [number];
  }

  function checkNumber(line, given) {
    const id = String(line.id);
    const rule = line.number;
    if (!normal(given || "")) return verdict(id, "empty");
    const [value, unit] = quantity(given);
    const units = listed(rule.unit).map((item) => normal(item).replace(/\.+$/, ""));
    if (value !== null && unit && !units.includes(unit)) {
      return { ...verdict(id, "wrong", line.hint || "", rule.wrong_unit || line.why || ""), own: true };
    }
    const close = (rule.tolerance || 0) + 1e-9;
    const wanted = listed(line.answer).map((item) => quantity(item)[0]);
    const meant = readings(given);
    if (wanted.some((w) => w !== null && meant.some((r) => Math.abs(r - w) <= close))) return verdict(id, "right");
    return verdict(id, "wrong", line.hint || "", line.why || "");
  }

  function checkLine(line, given) {
    const id = String(line.id);
    if (line.number) return checkNumber(line, listed(given)[0] || "");
    const got = [...new Set(listed(given).map(normal))].filter(Boolean).sort();
    if (!got.length) return verdict(id, "empty");
    const accepted = listed(line.answer).map(normal);
    let right;
    if (line.many) {
      const allowed = accepted.concat(listed(line.also).map(normal));
      right = accepted.every((item) => got.includes(item)) && got.every((item) => allowed.includes(item));
    } else {
      right = got.length === 1 && accepted.includes(got[0]);
    }
    if (right) return verdict(id, "right");
    const special = new Map(Object.entries(line.wrong || {}).map(([key, text]) => [normal(key), text]));
    const known = got.find((item) => special.has(item));
    if (known === undefined) return verdict(id, "wrong", line.hint || "", line.why || "");
    return { ...verdict(id, "wrong", line.hint || "", special.get(known)), own: true };
  }

  /* Any order with each place once that keeps the pairs of `before` is right. */
  function checkOrder(task, given) {
    const places = task.options.map((option) => normal(option.id));
    const put = new Map(task.lines.map((line) => [normal(line.id), normal(listed(given.get(normal(line.id)))[0] || "")]));
    const all = [...put.values()];
    const bad = new Set(
      [...put].filter(([, place]) => !places.includes(place) || all.indexOf(place) !== all.lastIndexOf(place)).map(([id]) => id)
    );
    for (const pair of task.before) {
      const [first, then] = pair.map(normal);
      if (!bad.has(first) && !bad.has(then) && places.indexOf(put.get(first)) >= places.indexOf(put.get(then))) {
        bad.add(first).add(then);
      }
    }
    return task.lines.map((line) => {
      const id = normal(line.id);
      if (!put.get(id)) return verdict(String(line.id), "empty");
      if (!bad.has(id)) return verdict(String(line.id), "right");
      return verdict(String(line.id), "wrong", line.hint || "", line.why || "");
    });
  }

  function ruleValue(rule, number) {
    for (const step of rule) {
      if (step.upto === undefined || step.upto === null || number <= step.upto) {
        return step.per === undefined ? step.value || 0 : Math.floor(number / step.per);
      }
    }
    return 0;
  }

  function checkExamples(task, answers) {
    const found = [];
    const numbers = [];
    const messages = task.messages || {};
    listed(answers.rows)
      .slice(0, task.rows)
      .forEach((row, index) => {
        const cells = listed(row).map(String);
        if (!cells.some((cell) => cell.replace(SPACE, ""))) return;
        const id = "row-" + (index + 1);
        const number = whole(cells[0] || "");
        const value = whole(cells[1] || "");
        if (number === null || value === null || number <= 0 || number % (task.step || 1)) {
          found.push(verdict(id, "wrong", messages.number || ""));
        } else if (value !== ruleValue(task.rule, number)) {
          found.push(verdict(id, "wrong", messages.value || ""));
        } else {
          found.push(verdict(id, "right"));
          numbers.push(number);
        }
      });
    if (!found.length) return [verdict("row-1", "empty")];
    if (found.some((line) => line.state !== "right")) return found;
    task.catch.forEach((need, index) => {
      if (!numbers.some((number) => number >= need.from && number <= need.to)) {
        found.push(verdict("catch-" + (index + 1), "wrong", need.hint || "", need.why || ""));
      }
    });
    return found;
  }

  function check(task, answers) {
    let lines;
    if (task.kind === "examples") {
      lines = checkExamples(task, answers);
    } else {
      const given = new Map(Object.entries(answers).map(([key, value]) => [normal(key), value]));
      lines =
        task.kind === "order" && task.before && task.before.length
          ? checkOrder(task, given)
          : task.lines.map((line) => checkLine(line, given.get(normal(line.id))));
    }
    return { passed: lines.every((line) => line.state === "right"), lines };
  }

  /* The changing data of an exercise, as in course_data.py: one start number, one task. */
  function hash(text) {
    let value = 0x811c9dc5;
    for (const byte of new TextEncoder().encode(text)) value = Math.imul(value ^ byte, 0x01000193);
    return value >>> 0;
  }

  function generator(seed) {
    return () => {
      seed = (seed + 0x6d2b79f5) | 0;
      let t = Math.imul(seed ^ (seed >>> 15), seed | 1);
      t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function drawn(rule, number, values) {
    const below = (count) => Math.floor(number() * count);
    if (rule.pick) return rule.pick[below(rule.pick.length)];
    if (rule.one_of) return values[rule.one_of][below(values[rule.one_of].length)];
    const low = rule.from;
    const step = rule.step || 1;
    const size = Math.floor((rule.to - low) / step) + 1;
    if (rule.count === undefined) return low + step * below(size);
    const pool = Array.from({ length: size }, (_, index) => low + step * index);
    const count = Math.min(rule.count, size);
    for (let index = 0; index < count; index += 1) {
      const other = index + below(size - index);
      [pool[index], pool[other]] = [pool[other], pool[index]];
    }
    const some = pool.slice(0, count);
    return rule.sorted ? some.sort((a, b) => a - b) : some;
  }

  function fits(condition, value) {
    if (condition.is !== undefined && value !== condition.is) return false;
    if (condition.min !== undefined && value < condition.min) return false;
    return !(condition.max !== undefined && value > condition.max);
  }

  function calculated(rule, values) {
    if (rule.op === "match") {
      const found = rule.table.filter((row) =>
        Object.entries(row.when).every(([name, condition]) => fits(condition, values[name]))
      );
      return found.length === 1 ? found[0].then : null;
    }
    const value = values[rule.of];
    if (rule.op === "binary") return value.toString(2);
    if (rule.op === "ones") return value.toString(2).split("1").length - 1;
    if (rule.op === "sum") return value.reduce((a, b) => a + b, 0);
    if (rule.op === "median") {
      const ordered = [...value].sort((a, b) => a - b);
      const both = ordered[Math.floor((ordered.length - 1) / 2)] + ordered[Math.floor(ordered.length / 2)];
      return both % 2 === 0 ? both / 2 : null;
    }
    if (rule.op === "halving") {
      let low = 0;
      let high = value.length - 1;
      for (let steps = 1; low <= high; steps += 1) {
        const middle = Math.floor((low + high) / 2);
        if (value[middle] === values[rule.find]) return steps;
        if (value[middle] < values[rule.find]) low = middle + 1;
        else high = middle - 1;
      }
      return null;
    }
    return rule.op === "value" ? value : null;
  }

  function valuesOf(task, start) {
    const values = {};
    for (const [name, rule] of Object.entries(task.data || {})) {
      values[name] = drawn(rule, generator(hash(start + ":" + name)), values);
    }
    for (const [name, rule] of Object.entries(task.calc || {})) values[name] = calculated(rule, values);
    return values;
  }

  const shown = (value) => (Array.isArray(value) ? value.map(shown).join(", ") : value === null ? "" : String(value));

  function filled(node, values) {
    if (typeof node === "string") {
      return Object.entries(values).reduce((text, [name, value]) => text.split("{" + name + "}").join(shown(value)), node);
    }
    if (Array.isArray(node)) return node.map((item) => filled(item, values));
    if (node && typeof node === "object") {
      return Object.fromEntries(Object.entries(node).map(([key, item]) => [key, filled(item, values)]));
    }
    return node;
  }

  function make(task, start) {
    if (!task.data) return task;
    const { data, calc, keep, say, ...fixed } = task;
    const made = filled(fixed, valuesOf(task, start));
    return say === undefined ? made : { ...made, say };
  }

  /* As `walked` in course_data.py: `check` has tried these start numbers and no others. */
  const STARTS = 1000;
  function walked(start) {
    return ((((start - 1) % STARTS) + STARTS) % STARTS) + 1;
  }
  if (typeof module !== "undefined") module.exports = { check, make, valuesOf, walked };
  if (typeof document === "undefined") return;

  /* The parts of a text; the words in backticks are code, as in every other text of a course. */
  function rich(text) {
    return String(text)
      .split(/`([^`]+)`/)
      .map((part, index) => {
        if (index % 2 === 0) return part;
        const code = document.createElement("code");
        code.textContent = part;
        return code;
      });
  }

  /* Paragraphs, code between ``` lines and tables of `|` lines, as in course_blocks.py. */
  function blocks(text) {
    const PART = /^```[^\n]*\n([\s\S]*?)^```[ \t]*$|((?:^\|[^\n]*(?:\n|$))+)/gm;
    const made = [];
    const plain = (part) => {
      for (const piece of part.split(/\n[ \t]*\n/)) if (piece.trim()) made.push(element("p", piece.trim()));
    };
    let end = 0;
    for (const match of String(text).matchAll(PART)) {
      plain(String(text).slice(end, match.index));
      end = match.index + match[0].length;
      if (match[1] !== undefined) {
        const pre = document.createElement("pre");
        const code = document.createElement("code");
        code.textContent = match[1];
        pre.append(code);
        made.push(pre);
        continue;
      }
      const table = document.createElement("table");
      const rows = match[2].split("\n").map((row) => row.trim()).filter((row) => row && !/^[|:\- ]+$/.test(row));
      rows.forEach((row, index) => {
        const tr = document.createElement("tr");
        for (const cell of row.split(/(?<!\\)\|/).slice(1, -1)) {
          tr.append(element(index ? "td" : "th", cell.trim().replaceAll("\\|", "|")));
        }
        table.append(tr);
      });
      made.push(table);
    }
    plain(String(text).slice(end));
    return made;
  }

  /* The text of a line: its first paragraph names the control, code and tables stand under it. */
  function named(tag, text, attributes) {
    const cut = String(text).search(/\n[ \t]*\n|\n(?=```|\|)|^(?=```|\|)/);
    const head = element(tag, cut < 0 ? text : String(text).slice(0, cut), attributes);
    if (cut < 0) return [head];
    const more = element("div", "", { class: "task-more" });
    more.append(...blocks(String(text).slice(cut).replace(/^\n+/, "")));
    return [head, more];
  }

  function element(tag, text, attributes) {
    const made = document.createElement(tag);
    if (text) made.append(...rich(text));
    for (const [name, value] of Object.entries(attributes || {})) made.setAttribute(name, value);
    return made;
  }

  function stored(key) {
    try {
      return JSON.parse(localStorage.getItem(key)) || {};
    } catch {
      return {};
    }
  }

  function store(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* private mode: the draft lasts as long as the page */
    }
  }

  /* One line of the form: returns its box, how to read it and how to fill it. */
  function field(task, line, name) {
    const options = line.options || task.options || [];
    if (task.kind === "choose") {
      const box = element("fieldset", "", { class: "task-line" });
      box.append(...named("legend", line.text));
      const inputs = options.map((option) => {
        const label = element("label");
        const input = element("input", "", { type: line.many ? "checkbox" : "radio", name, value: option.id });
        label.append(input, element("span", option.text));
        box.append(label);
        return input;
      });
      return {
        box,
        read: () => inputs.filter((input) => input.checked).map((input) => input.value),
        fill: (value) => inputs.forEach((input) => (input.checked = listed(value).includes(input.value))),
      };
    }
    const box = element("div", "", { class: "task-line" });
    box.append(...named("label", line.text, { for: name }));
    let control;
    if (task.kind === "text") {
      control = element("input", "", { type: "text", id: name, autocomplete: "off" });
    } else {
      control = element("select", "", { id: name });
      control.append(element("option", task.say.pick, { value: "" }));
      for (const option of options) control.append(element("option", option.text.replaceAll("`", ""), { value: option.id }));
    }
    box.append(control);
    return { box, control, read: () => control.value, fill: (value) => (control.value = value || "") };
  }

  const newStart = () => walked(crypto.getRandomValues(new Uint32Array(1))[0]);

  /* The start number of the address (`?start=12`), else a new one. */
  function startNumber() {
    const asked = Number(new URLSearchParams(location.search).get("start"));
    return Number.isInteger(asked) && asked > 0 ? walked(asked) : newStart();
  }

  function changing(section, source) {
    const holder = section.querySelector(".task-form");
    const draw = (start) => {
      const values = valuesOf(source, start);
      const given = Object.keys(source.data).map((name) => name + "=" + shown(values[name]));
      const task = make(source, start);
      task.key += "/" + start;
      const title = source.say.exercise.replace("{number}", source.key.split("/").pop()).replace("{title}", task.title);
      section.querySelector("h2").replaceChildren(...rich(title));
      section.querySelector(".task-prompt").replaceChildren(...blocks(task.prompt));
      form(section, task);
      const again = element("button", source.say.again, { type: "button" });
      again.addEventListener("click", () => {
        draw(newStart());
        section.querySelector("select, input").focus();
      });
      const text = source.say.number.replace("{start}", start).replace("{values}", given.join("; "));
      holder.append(element("p", text + " " + source.say.repeat.replace("{start}", start), { class: "task-kept" }), again);
    };
    draw(startNumber());
  }

  function form(section, task) {
    const holder = section.querySelector(".task-form");
    const made = element("form", "", { novalidate: "" });
    const key = "task:" + document.body.dataset.course + ":" + task.key;
    const prefix = "task-" + task.key.replace("/", "-") + "-";
    const fields = new Map();
    const tries = new Map();
    if (task.kind === "examples") {
      for (let row = 0; row < task.rows; row += 1) {
        const box = element("fieldset", "", { class: "task-line task-row" });
        box.append(element("legend", task.say.row.replace("{number}", row + 1)));
        const inputs = task.columns.map((title) => {
          const label = element("label");
          const input = element("input", "", { type: "text", inputmode: "numeric", autocomplete: "off" });
          label.append(element("span", title), input);
          box.append(label);
          return input;
        });
        fields.set("row-" + (row + 1), {
          box,
          read: () => inputs.map((input) => input.value),
          fill: (value) => inputs.forEach((input, i) => (input.value = (value || [])[i] || "")),
        });
      }
    } else {
      task.lines.forEach((line) => fields.set(String(line.id), field(task, line, prefix + line.id)));
    }
    for (const [id, item] of fields) {
      item.message = element("p", "", { class: "task-message", id: prefix + id + "-message" });
      item.box.setAttribute("aria-describedby", item.message.id);
      if (item.control) item.control.setAttribute("aria-describedby", item.message.id);
      item.box.append(item.message);
      made.append(item.box);
    }
    const answers = () =>
      task.kind === "examples"
        ? { rows: [...fields.values()].map((item) => item.read()) }
        : Object.fromEntries([...fields].map(([id, item]) => [id, item.read()]));
    const draft = stored(key);
    [...fields].forEach(([id, item], index) =>
      item.fill(task.kind === "examples" ? (draft.rows || [])[index] : draft[id])
    );
    const button = element("button", task.say.check, { type: "submit" });
    const summary = element("div", "", { class: "task-summary", role: "status" });
    made.append(button, element("p", task.say.kept, { class: "task-kept" }), summary);
    made.addEventListener("input", () => store(key, answers()));
    made.addEventListener("submit", (event) => {
      event.preventDefault();
      store(key, answers());
      show(task, fields, tries, summary, check(task, answers()));
    });
    holder.replaceChildren(made);
  }

  /* The hint comes first; the reason only when the same line fails again. */
  function show(task, fields, tries, summary, result) {
    for (const item of fields.values()) {
      item.message.textContent = "";
      delete item.box.dataset.state;
    }
    const spoken = [];
    let right = 0;
    for (const line of result.lines) {
      const item = fields.get(line.id);
      let text = task.say[line.state];
      if (line.state === "right") right += 1;
      if (line.state === "wrong") {
        const seen = (tries.get(line.id) || 0) + 1;
        tries.set(line.id, seen);
        if (line.hint) text += ". " + task.say.hint + " " + line.hint;
        if ((seen > 1 || line.own) && line.why) text += " " + task.say.why + " " + line.why;
      }
      if (item) {
        item.message.replaceChildren(...rich(text));
        item.box.dataset.state = line.state;
      } else {
        if (!spoken.length) spoken.push(task.say.uncaught);
        spoken.push(text);
      }
    }
    const total = result.lines.filter((line) => fields.has(line.id)).length;
    const count = task.say.count.replace("{right}", right).replace("{all}", total);
    const end = result.passed ? task.say.passed : task.say.not_yet;
    summary.replaceChildren(...[end, count, ...spoken].map((text) => element("p", text)));
  }

  for (const section of document.querySelectorAll("section.task")) {
    const task = JSON.parse(section.querySelector('script[type="application/json"]').textContent);
    (task.data ? changing : form)(section, task);
  }
})();
