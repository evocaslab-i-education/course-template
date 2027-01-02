"""The first page of the site: where to go on, what is due, the paths one at a time, and the search.

It reads whole without a script. `course_home.js` adds what the learner's log knows: the state of
each block, the next one to open and how many questions wait today.
"""

from __future__ import annotations

import html
from typing import NamedTuple

from course_changes import news_card, updated_badge
from course_closed import block_anchor
from course_look import icon
from course_map import words
from course_offline import ARCHIVE

HOUR = 60


class Card(NamedTuple):
    """A block as a step of a path."""

    title: str
    url: str
    # Its name in the learner's log, and the attribute with its old names.
    key: str
    was: str
    # What it teaches, in a sentence or two; empty when its text is not here.
    note: str
    needs: list[str]
    minutes: int


class Route(NamedTuple):
    """One path of the course."""

    id: str
    title: str
    cards: list[Card]


def duration(minutes: int, lang: str) -> str:
    """Return a time that a person can plan with: minutes, or hours in halves."""
    say = words("home", lang)
    if minutes < HOUR:
        return say["minutes"].format(count=minutes)
    return say["hours"].format(count=f"{round(minutes / HOUR * 2) / 2:g}")


def card_item(card: Card, number: int, lang: str) -> str:
    """Return a block of a path; the script fills its state."""
    say = words("home", lang)
    facts = [duration(card.minutes, lang)] if card.minutes else []
    if card.needs:
        facts.append(f"{say['needs']}: {', '.join(card.needs)}")
    note = f"<p>{html.escape(card.note)}</p>" if card.note else ""
    meta = f'<p class="ui-card__meta">{html.escape(" · ".join(facts))}</p>' if facts else ""
    return (
        f'<li class="ui-card" data-block="{html.escape(card.key)}"{card.was}>'
        f'<span class="number" aria-hidden="true">{number}</span>'
        f"<h3>{block_anchor(card.title, card.url, lang)}</h3>"
        f'{note}{meta}<span class="ui-badge state" hidden></span>{updated_badge(lang)}</li>'
    )


def chooser(routes: list[Route], lang: str) -> str:
    """Return the paths: radio buttons show one at a time, also without a script."""
    say = words("home", lang)
    parts: list[str] = []
    for at, route in enumerate(routes):
        name = html.escape(route.id)
        cards = "\n".join(card_item(card, i, lang) for i, card in enumerate(route.cards, 1))
        if len(routes) > 1:
            checked = " checked" if at == 0 else ""
            parts += [
                f'<input type="radio" name="path" id="path-{name}" value="{name}"{checked}>',
                f'<label for="path-{name}">{html.escape(route.title)}</label>',
            ]
        parts += [
            f'<section data-path="{name}"><h2>{html.escape(route.title)}</h2>\n',
            f'<p class="facts">{facts(route, lang)}</p>\n<ol>{cards}</ol></section>',
        ]
    group = f' role="group" aria-label="{html.escape(say["paths"])}"' if len(routes) > 1 else ""
    return f'<div class="paths"{group}>\n{"".join(parts)}\n</div>\n'


def facts(route: Route, lang: str) -> str:
    """Return the size of a path; its time only when every block names its own."""
    say = words("home", lang)
    found = [say["blocks"].format(count=len(route.cards))]
    minutes = [card.minutes for card in route.cards]
    if minutes and all(minutes):
        found.append(say["total"].format(time=duration(sum(minutes), lang)))
    return html.escape(" · ".join(found))


def hero(title: str, description: str, routes: list[Route], lang: str) -> str:
    """Return the head of the page: the name, the promise and one thing to do."""
    say = words("home", lang)
    lead = f'<p class="lead">{html.escape(description)}</p>\n' if description else ""
    first = [card.url for route in routes for card in route.cards if card.url][:1]
    go = "".join(
        f'<p><a id="go" class="button" href="{html.escape(url)}">{say["start"]}</a></p>\n'
        for url in first
    )
    data = " ".join(
        f'data-{key.replace("_", "-")}="{html.escape(say[key])}"'
        for key in ("start", "continue", "finished", "done_of", "new", "going", "done")
    )
    return (
        f'<section class="hero" {data} data-weak="{html.escape(say["weak_state"])}">\n'
        f"<h1>{html.escape(title)}</h1>\n{lead}{go}"
        '<div id="standing" hidden><progress aria-labelledby="done-of"></progress>'
        '<span id="done-of" role="status"></span></div>\n</section>\n'
    )


def search_section(lang: str) -> str:
    """Return the search box; hidden without its script."""
    say = words("site", lang)
    found, none = html.escape(say["found"]), html.escape(say["none"])
    return (
        f'<section id="search" data-found="{found}" data-none="{none}" hidden>\n'
        f'<label for="query">{say["search"]}</label>\n<p class="field">{icon("search")}'
        '<input id="query" type="search" autocomplete="off"></p>\n'
        '<p role="status"></p>\n<ul></ul>\n</section>\n'
    )


def today_section(lang: str) -> str:
    """Return what waits today; hidden while the log names nothing to do."""
    say = words("home", lang)
    return (
        f'<section id="today" class="ui-card" data-due="{html.escape(say["due"])}" hidden>\n'
        f"<h2>{say['today']}</h2>\n"
        f'<p class="count"></p>\n<p class="review"><a href="due.{lang}.html">{say["review"]}</a>'
        f'</p>\n<p class="look" hidden>{say["weak"]} <a></a></p>\n</section>\n'
    )


def now_section(lang: str) -> str:
    """Return what can be opened now and which exercises wait; hidden until something is begun."""
    say = words("home", lang)
    return (
        f'<section id="now" class="ui-card" data-opens="{html.escape(say["opens"])}"'
        f' data-exercise="{html.escape(say["exercise"])}" hidden>\n'
        f'<div class="open"><h2>{say["now"]}</h2>\n<ul></ul>\n'
        f'<p><a href="tree.{lang}.html">{say["map"]}</a></p></div>\n'
        f'<div class="again" hidden><h2>{say["again"]}</h2>\n'
        f"<p>{say['again_rule']}</p>\n<ul></ul></div>\n"
        "</section>\n"
    )


class Home(NamedTuple):
    """What the first page shows."""

    title: str
    description: str
    routes: list[Route]
    # The list of the study packs, HTML.
    packs: str
    # Whether there is a page of what is due.
    due: bool
    # Whether to link the zip: the pages inside it do not.
    offline: bool
    # Whether there is a page of what changed.
    news: bool = False


def home_body(home: Home, lang: str) -> str:
    """Return the body of the first page."""
    say, site = words("home", lang), words("site", lang)
    offline = ""
    if home.offline:
        offline = (
            f'<section class="ui-card"><h2>{say["offline"]}</h2>\n'
            f'<p><a href="{ARCHIVE}" download>{site["offline"]}</a></p></section>\n'
        )
    return (
        '<div class="start-page">\n'
        f"{hero(home.title, home.description, home.routes, lang)}"
        f"{now_section(lang)}"
        f"{chooser(home.routes, lang)}"
        f'<div class="side">\n{today_section(lang) if home.due else ""}{search_section(lang)}'
        f'<section class="ui-card"><h2>{site["tree"]}</h2>\n'
        f'<p>{say["tree"]}</p>\n<p><a href="tree.{lang}.html">{site["tree"]}</a></p></section>\n'
        f"{news_card(lang) if home.news else ''}{offline}{home.packs}</div>\n</div>\n"
        f'<script src="search.{lang}.js" defer></script>\n'
        '<script src="course_search.js" defer></script>\n'
        '<script src="course_home.js" defer></script>'
    )
