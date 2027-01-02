"""Both drawings of the technology tree for the tests, without the network and without the shell's Atlas."""

import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "template" / "tools"))

import course_atlas

REAL = os.environ.get("COURSE_ATLAS", "")
# Writes SVG in the form of `evocaslab-atlas render --links` (0.2.0).
STAND_IN = """#!{python}
import html, json, sys
from pathlib import Path
root = Path(sys.argv[3])
assert sys.argv[1:3] == ["render", "tree"] and sys.argv[-2:] == ["--links", "page"]
print('<svg data-atlas="tree" viewBox="0 0 9 9" role="group" aria-label="tree"><title>tree</title><desc>x\\ny</desc>')
for file in sorted((root / "relations").glob("*")):
    line = json.loads(file.read_text())
    dash = ' stroke-dasharray="6 4"' if line["async"] else ""
    print(f'<g class="m-edge" data-from="{{line["from"]}}" data-to="{{line["to"]}}">'
          f'<path d="{{line["from"]}} {{line["to"]}} {{line["async"]}}" class="f-arrow"{{dash}}/></g>')
for file in sorted((root / "elements").glob("*")):
    e = json.loads(file.read_text())
    form = e["tags"][0]
    rows = "".join(f'<tspan x="60" dy="{{16 * bool(i)}}">{{html.escape(row)}}</tspan>'
                   for i, row in enumerate(e["name"].split("\\n")))
    print(f'<g id="t/{{e["id"]}}" data-atlas-tags="{{form}}" class="m-node" data-n="{{e["id"]}}">'
          f'<a href="{{html.escape(e["links"][0]["ref"])}}"><title>{{html.escape(e["name"])}}</title>'
          f'<rect x="10" y="20" width="100" height="36" rx="{{25 if form == "terminal" else 6}}" class="f-{{form}}"/>'
          f'<text x="60" y="42" text-anchor="middle" class="f-ink">{{rows}}</text></a></g>', end="")
print("</svg>")
"""


def stand_in(folder: Path, text: str = STAND_IN) -> str:
    """Write a program that answers like Atlas."""
    file = folder / "atlas-stand-in"
    _ = file.write_text(text.format(python=sys.executable), encoding="utf-8")
    file.chmod(0o755)
    return str(file)


@pytest.fixture(autouse=True)
def no_atlas_and_no_network(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Draw without Atlas, unless a test asks for it; never download."""

    def download(address: str) -> bytes:
        message = f"a test must not read {address}"
        raise AssertionError(message)

    pin = tmp_path / "no-atlas.json"
    _ = pin.write_text(json.dumps({"source": "", "version": "", "archives": {}}), encoding="utf-8")
    monkeypatch.setattr(course_atlas, "PIN", pin)
    monkeypatch.setattr(course_atlas, "download", download)
    monkeypatch.delenv("COURSE_ATLAS", raising=False)
    # The checker answers in the language of the machine: a test sets its own.
    for name in ("COURSE_LANG", "LC_ALL", "LC_MESSAGES", "LANG"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("COURSE_CACHE", str(tmp_path / "cache"))


@pytest.fixture(
    params=[
        "own",
        "atlas",
        pytest.param("real atlas", marks=pytest.mark.skipif(not REAL, reason="no COURSE_ATLAS")),
    ]
)
def drawn_by(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> str:
    """Run a test with each drawing: the tool's own, and the one of Atlas."""
    name = str(request.param)
    if name != "own":
        monkeypatch.setenv("COURSE_ATLAS", REAL if name == "real atlas" else stand_in(tmp_path))
    return name
