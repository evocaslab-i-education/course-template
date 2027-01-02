// The page of the technology tree: the state of each block, where to start, the marks of the learner, and the way to a
// chosen block with its panel.
"use strict";

(() => {
  const { read, write } = window.courseMarks;
  const { MARKS, find, now, needs, opens, follow } = window.courseUpdates;
  const tree = document.getElementById("tree");
  const drawing = document.querySelector(".drawing");
  const panel = document.getElementById("panel");
  const items = [...tree.querySelectorAll("li[data-block]")];
  const itemOf = (block) => items.find((item) => item.dataset.block === block);

  const stateOf = (block, required, saved) => {
    if (saved[block] === "done") return "done";
    return required.every((need) => saved[need] === "done") ? "available" : "locked";
  };

  // The chosen block, and what gets the focus back when its panel closes.
  let chosen = "";
  let opener = null;

  // A block of a course that is not public yet has a title without an address.
  const point = (link, block) => {
    const title = itemOf(block).querySelector(".title");
    if (title.hasAttribute("href")) link.href = title.getAttribute("href");
    else link.removeAttribute("href");
    link.textContent = title.textContent;
    return link;
  };
  const linkTo = (block) => point(document.createElement("a"), block);
  const hasPage = (block) => Boolean(itemOf(block)?.querySelector(".title[href]"));

  // Light up the way: numbers on what is missing, thick lines before the block, dashed ones after it.
  const showWay = () => {
    const missing = chosen ? now().missing(chosen).map((block) => block.names[0]) : [];
    const before = chosen ? needs(chosen) : new Set();
    const after = chosen ? opens(chosen) : new Set();
    const roleOf = (block) => {
      if (block === chosen) return "chosen";
      return before.has(block) ? "before" : after.has(block) ? "after" : "";
    };
    const say = panel.dataset;
    drawing.toggleAttribute("data-chosen", Boolean(chosen));
    for (const box of drawing.querySelectorAll(".box")) {
      box.dataset.role = roleOf(box.dataset.block);
      const place = missing.indexOf(box.dataset.block) + 1;
      if (place) box.querySelector(".mark").textContent = String(place);
    }
    for (const line of drawing.querySelectorAll("[data-block-from]")) {
      const from = line.dataset.blockFrom;
      const to = line.dataset.blockTo;
      const leads = before.has(from) && (to === chosen || before.has(to));
      const follows = after.has(to) && (from === chosen || after.has(from));
      line.dataset.role = line.classList.contains("useful") ? "" : leads ? "before" : follows ? "after" : "";
    }
    for (const item of items) {
      const block = item.dataset.block;
      const role = roleOf(block);
      item.dataset.role = role;
      const place = missing.indexOf(block) + 1;
      const text = place ? say.onWay.replace("{number}", String(place)) : role === "before" ? say.wayDone : say.wayAfter;
      const badge = item.querySelector(".relation");
      badge.textContent = text;
      badge.hidden = role !== "before" && role !== "after";
      item.querySelector(".way").setAttribute("aria-expanded", String(block === chosen && item.contains(panel)));
    }
    if (!chosen) return;
    const item = itemOf(chosen);
    const link = linkTo(chosen);
    panel.querySelector("h2").textContent = link.textContent;
    const facts = [item.querySelector(".state").textContent, item.querySelector(".time")?.textContent];
    if (!item.querySelector(".updated").hidden) facts.push(item.querySelector(".updated").textContent);
    panel.querySelector(".panel-facts").textContent = facts.filter(Boolean).join(" · ");
    const goal = panel.querySelector(".panel-goal");
    goal.textContent = item.querySelector(".goal")?.textContent ?? "";
    goal.hidden = !goal.textContent;
    panel.querySelector(".way-none").hidden = missing.length > 0;
    panel.querySelector(".way-list").replaceChildren(
      ...missing.map((block) => {
        const line = document.createElement("li");
        line.append(linkTo(block));
        return line;
      }),
    );
    const next = window.courseBlocks.filter((block) => block.needs.includes(chosen)).map((block) => linkTo(block.names[0]));
    panel.querySelector(".panel-after span").replaceChildren(...next.flatMap((one, i) => (i ? [", ", one] : [one])));
    panel.querySelector(".panel-after").hidden = !next.length;
    const go = panel.querySelector(".button");
    go.href = link.href;
    go.hidden = !link.href;
  };

  // Scroll the drawing sideways to a box that is not wholly in its frame.
  const bringIn = (block) => {
    const box = [...drawing.querySelectorAll(".box")].find((one) => one.dataset.block === block)?.getBoundingClientRect();
    const frame = drawing.getBoundingClientRect();
    if (!box || (box.left >= frame.left && box.right <= frame.right)) return;
    drawing.scrollLeft += box.left + box.width / 2 - frame.left - frame.width / 2;
  };

  const choose = (block, from) => {
    chosen = block;
    opener = from;
    // Below the drawing, or inside the item of the list that was chosen.
    if (drawing.contains(from)) drawing.after(panel);
    else itemOf(block).append(panel);
    panel.hidden = false;
    showWay();
    panel.focus({ preventScroll: true });
    // The panel beside the drawing makes it narrower.
    if (drawing.contains(from)) bringIn(block);
    else panel.scrollIntoView({ block: "nearest" });
  };
  const close = () => {
    chosen = "";
    panel.hidden = true;
    // The marks of the drawing come back too.
    showTree();
    opener?.focus({ preventScroll: true });
  };

  const showTree = () => {
    const saved = read();
    const done = { core: 0, extra: 0 };
    for (const item of items) {
      const block = item.dataset.block;
      const state = stateOf(block, item.dataset.needs.split(" ").filter(Boolean), saved);
      if (state === "done") done["optional" in item.dataset ? "extra" : "core"] += 1;
      item.dataset.state = state;
      const text = item.querySelector(".state");
      text.textContent = `${MARKS[state]} ${tree.dataset[state]}`;
      text.hidden = false;
      item.querySelector("label").hidden = false;
      item.querySelector("input").checked = state === "done";
      for (const box of drawing.querySelectorAll(".box")) {
        if (box.dataset.block !== block) continue;
        box.dataset.state = state;
        box.querySelector(".mark").textContent = MARKS[state];
      }
    }
    // Start here: the first core block to do, else any block to do; with nothing left, no line.
    // A block without a page is no place to start, and does not keep the ones after it waiting here.
    const open = items.filter(({ dataset }) => {
      const required = dataset.needs.split(" ").filter(Boolean);
      return dataset.state !== "done" && hasPage(dataset.block) && required.every((need) => saved[need] === "done" || !hasPage(need));
    });
    const next = open.find((item) => !("optional" in item.dataset)) ?? open[0];
    tree.dataset.next = next?.dataset.block ?? "";
    const start = document.getElementById("start");
    if (start) {
      start.hidden = !next;
      if (next) point(start.querySelector("a"), next.dataset.block);
    }
    document.getElementById("count").textContent = tree.dataset.count
      .replace("{done}", String(done.core))
      .replace("{all}", String(items.length))
      .replace("{core}", String(done.core))
      .replace("{cores}", String(items.filter((item) => !("optional" in item.dataset)).length))
      .replace("{extra}", String(done.extra));
    showWay();
  };

  tree.addEventListener("change", (event) => {
    const item = event.target.closest("li[data-block]");
    if (item) write(item, event.target.checked);
  });
  for (const item of items) {
    const button = item.querySelector(".way");
    button.hidden = false;
    // A second press closes the panel; one that is open at the drawing moves here.
    button.addEventListener("click", () => (chosen && item.contains(panel) ? close() : choose(item.dataset.block, button)));
  }
  drawing.addEventListener("click", (event) => {
    const box = event.target.closest(".box");
    // A click with a key opens the page in a new tab, as on any link.
    if (!box || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    choose(box.dataset.block, drawing);
  });
  panel.querySelector(".close").addEventListener("click", close);
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && chosen && !event.defaultPrevented) close();
  });

  const reset = document.getElementById("reset");
  reset.hidden = false;
  reset.addEventListener("click", () => {
    if (window.confirm(tree.dataset.sure)) window.courseProgress.clear();
  });
  for (const [state, sign] of Object.entries(MARKS)) document.querySelector(`.sign-${state}`).textContent = sign;
  document.querySelector(".legend").hidden = false;
  document.querySelector(".hint").hidden = false;
  // It runs after every change of the log, also from another tab or with the back button.
  follow(showTree);

  // A link from the page of a block: `#block-<id>`.
  const fromAddress = () => {
    const item = items.find((one) => one.id && one.id === decodeURIComponent(location.hash.slice(1)));
    if (!item) return;
    const wide = drawing.getClientRects().length > 0;
    choose(item.dataset.block, wide ? drawing : item.querySelector(".way"));
    if (wide) drawing.scrollIntoView({ block: "start" });
  };
  fromAddress();
  window.addEventListener("hashchange", fromAddress);

  // A narrow screen shows a part of the drawing: open it at the block that "start here" names.
  if (!chosen) bringIn(tree.dataset.next);
})();
