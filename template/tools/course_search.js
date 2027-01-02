// The search over the blocks. The index is `window.courseSearch` from search.<lang>.js: [title, address, text].
"use strict";

(() => {
  const fold = (text) => text.toLocaleLowerCase().replace(/[’ʼ]/g, "'").replaceAll("ё", "е");

  // Every word of the query has to stand in the title or the text; blocks that hold them in the title come first.
  const search = (index, query) => {
    const words = fold(query).split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const holds = (text) => words.every((word) => text.includes(word));
    const found = index
      .map(([title, url, text]) => ({ title, url, head: fold(title), all: fold(`${title} ${text}`) }))
      .filter((entry) => holds(entry.all));
    return found.sort((a, b) => holds(b.head) - holds(a.head)).map(({ title, url }) => ({ title, url }));
  };

  if (typeof module !== "undefined") module.exports = { search };
  if (typeof document === "undefined") return;

  const box = document.getElementById("search");
  if (!box || !window.courseSearch) return;
  const input = box.querySelector("input");
  const list = box.querySelector("ul");
  const status = box.querySelector("[role=status]");
  input.addEventListener("input", () => {
    const found = search(window.courseSearch, input.value);
    list.replaceChildren(
      ...found.map(({ title, url }) => {
        const link = document.createElement("a");
        link.href = url;
        link.textContent = title;
        const item = document.createElement("li");
        item.append(link);
        return item;
      }),
    );
    if (!input.value.trim()) status.textContent = "";
    else status.textContent = found.length ? box.dataset.found.replace("{count}", found.length) : box.dataset.none;
  });
  // The arrows walk from the field through the found blocks and back; Enter opens the first one; Escape clears.
  box.addEventListener("keydown", (event) => {
    const stops = [input, ...list.querySelectorAll("a")];
    const at = stops.indexOf(document.activeElement);
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (step) stops[at + step]?.focus();
    else if (event.key === "Enter" && at === 0) stops[1]?.click();
    else if (event.key === "Escape" && input.value) {
      input.value = "";
      input.dispatchEvent(new Event("input"));
      input.focus();
    } else return;
    event.preventDefault();
  });
  box.hidden = false;
})();
