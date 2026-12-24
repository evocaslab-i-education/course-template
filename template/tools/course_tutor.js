// Feedback on an open answer, only on pages of `course.py serve`. Everything from the server is put in as text.
// It changes no rating and nothing in the log.
"use strict";

(() => {
  const say = document.currentScript.dataset;
  const element = (name, text = "", attributes = {}) => {
    const made = document.createElement(name);
    made.textContent = text;
    for (const [key, value] of Object.entries(attributes)) made.setAttribute(key, value);
    return made;
  };

  // `form` is the open question after "Show the model answer"; `q` is its name in the log.
  const offer = (form, q) => {
    const answer = form.querySelector("textarea").value;
    const names = [...form.querySelectorAll(".points li")];
    const box = element("div", "", { class: "tutor" });
    const button = element("button", say.ask, { type: "button", class: "ui-chip" });
    const cancel = element("button", say.cancel, { type: "button", class: "ui-chip" });
    // In the page before anything is said, so that a screen reader hears it.
    const result = element("div", "", { role: "status", "aria-live": "polite" });
    const status = element("p");
    result.append(status);
    cancel.hidden = true;
    box.append(element("p", say.where), button, cancel, result);
    form.append(box);

    const show = (points) => {
      const list = element("ul");
      points.forEach((point, at) => {
        const item = element("li");
        item.append(...[...names[at].childNodes].map((node) => node.cloneNode(true)));
        item.append(": ", element("strong", say[point.verdict]));
        if (point.quote) item.append(" ", element("q", point.quote));
        list.append(item);
      });
      status.textContent = say.note;
      result.append(list);
    };

    // The request that runs; none while this is null.
    let running = null;
    // The next question replaces this one: its request ends.
    const left = new MutationObserver(() => {
      if (!form.isConnected) end();
    });
    const end = () => {
      running?.abort();
      running = null;
      left.disconnect();
      // The focus stays with the learner: it moves only off a button that goes away.
      if (document.activeElement === cancel) button.focus();
      cancel.hidden = true;
      button.removeAttribute("aria-disabled");
    };
    cancel.addEventListener("click", () => {
      end();
      status.textContent = say.cancelled;
    });

    button.addEventListener("click", async () => {
      if (running) return;
      const request = new AbortController();
      running = request;
      left.observe(document.body, { childList: true, subtree: true });
      // Not `disabled`: the focus stays on the button.
      button.setAttribute("aria-disabled", "true");
      cancel.hidden = false;
      result.replaceChildren(status);
      status.textContent = say.wait;
      let code = "failed";
      let points = null;
      try {
        const response = await fetch("/tutor", {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Course-Token": say.token },
          body: JSON.stringify({ q, lang: say.lang, answer }),
          signal: request.signal,
        });
        const body = await response.json();
        if (response.ok) points = body.points;
        else code = body.error;
      } catch {
        // Cancelled, or the server is gone or sent something else.
      }
      if (running !== request) return;
      end();
      if (points) show(points);
      else status.textContent = say[code] ?? say.failed;
    });
  };

  window.courseTutor = { offer };
})();
