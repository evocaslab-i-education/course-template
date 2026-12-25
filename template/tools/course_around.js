// A block page: the state of the blocks before and after it, and "you can now start" when it is done.
"use strict";

(() => {
  const updates = window.courseUpdates;
  const own = document.getElementById("mark-done")?.dataset.block;
  const opens = document.getElementById("opens");
  const heading = opens?.querySelector("h2");
  const plain = heading?.textContent;

  const show = () => {
    const now = updates.now();
    for (const item of document.querySelectorAll(".around li[data-block], #opens li[data-block]")) {
      const say = item.closest("[data-done]").dataset;
      const state = now.stateOf(item.dataset.block);
      item.dataset.state = state;
      const text = item.querySelector(".state");
      // At the end of the page a closed block names what it still needs.
      const still = now.missing(item.dataset.block).map((block) => block.title);
      const locked = say.still ? say.still.replace("{blocks}", still.join(", ")) : say.locked;
      text.textContent = `${updates.MARKS[state]} ${state === "locked" ? locked : say[state]}`;
      text.hidden = false;
      const also = item.querySelector(".also");
      if (also) also.hidden = true;
    }
    if (!opens) return;
    // What can start now comes first; the list is touched only when its order changes.
    const list = opens.querySelector("ul");
    const items = [...list.children];
    const sorted = items.toSorted((a, b) => (b.dataset.state === "available") - (a.dataset.state === "available"));
    if (sorted.some((item, i) => item !== items[i])) list.append(...sorted);
    const ready = now.isDone(own) && opens.querySelector('li[data-state="available"]');
    heading.textContent = ready ? opens.dataset.now : plain;
  };
  updates.follow(show);
})();
