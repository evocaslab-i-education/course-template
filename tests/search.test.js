// The search over the blocks. Run by tests/test_course_offline.py with `node --test`.
"use strict";

const test = require("node:test");
const assert = require("node:assert");
const path = require("node:path");
const { search } = require(path.join(__dirname, "..", "template", "tools", "course_search.js"));

const index = [
  ["Files", "blocks/files/en.html", "Read a file in a container."],
  ["Containers", "blocks/containers/en.html", "Run an image."],
  ["Комп’ютер", "blocks/pc/uk.html", "Пам'ять і диск."],
];
const urls = (query) => search(index, query).map((found) => found.url);

test("every word has to stand on the page, a title first", () => {
  assert.deepStrictEqual(urls("container"), ["blocks/containers/en.html", "blocks/files/en.html"]);
  assert.deepStrictEqual(urls("FILE container"), ["blocks/files/en.html"]);
  assert.deepStrictEqual(urls("image file"), []);
  assert.deepStrictEqual(urls("  "), []);
});

test("a Russian word is found with or without the dots of ё", () => {
  const found = (query) => search([["Счётчик", "ru.html", "Ещё один отчет."]], query).length;
  assert.deepStrictEqual(["счетчик", "СЧЁТЧИК", "еще отчёт"].map(found), [1, 1, 1]);
});

test("both apostrophes are one", () => {
  assert.deepStrictEqual(urls("комп'ютер пам’ять"), ["blocks/pc/uk.html"]);
});
