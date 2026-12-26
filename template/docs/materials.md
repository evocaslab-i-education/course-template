# Extra materials and the time of a block

Two optional keys of a block in `course.yaml`. A block without them looks as before.

## What an author writes

```yaml
  - id: ownership
    # ... the other keys of the block
    minutes: 45            # still the one number that the first page adds up
    time: {practise: 25, optional: 15}   # your estimate for exercises and quizzes, in minutes
    materials:
      - url: https://doc.rust-lang.org/book/ch04-01-what-is-ownership.html
        title: "What is Ownership?"
        kind: read
        need: needed
        lang: en
        why: {uk: "Ті самі правила на прикладі з купою.", en: "The same rules, shown with the heap."}
        checked: 2026-12-26
```

| Key | Meaning |
| --- | --- |
| `url` | `http` or `https`, a public host |
| `title` | the title of the material, in its own language, one line |
| `kind` | `read`, `watch`, `do`, `lookup` (to look something up; takes no planned time) |
| `need` | `needed` or `optional` |
| `lang` | the language of the material: `en`, `uk`, ... |
| `why` | one line per language of the course: what the learner gets from it |
| `minutes` | your own number. Required for `do`, refused for `lookup`; for `read` and `watch` the tool can count it |
| `checked` | the day you opened it and it said what `why` says |

A block lists at most five materials. Choose; a long list is not read.

## The three times

A block page shows them apart, each as a range in steps of five minutes ("20 to 30 min"):

- **Reading**: the words and code lines of the block's text (counted at every build) and the needed materials to
  `read` or `watch`.
- **Practice**: `time.practise`, your estimate for the exercises and the quiz, and the needed materials to `do`.
- **Optional**: `time.optional` and the optional materials. It is in neither of the other two.

A time of zero is not shown: without `time.practise` the page says nothing about practice, so write it for every block
with exercises. `minutes` keeps its meaning (about how long the block takes) and still feeds the first page and the
technology tree; on a block page the three times stand in its place.

## Rates

They stand in `tools/course_time.py`. Only the first is measured.

| Rate | Value | Source |
| --- | --- | --- |
| English prose | 238 words a minute | Brysbaert, "How many words do we read per minute?", 2019: adults, non-fiction |
| Technical text | 0.6 of prose | **our own guess** |
| Ukrainian | 0.85 of English | **our own guess** |
| Code | 12 lines a minute | **our own guess** |

So treat a time as a rough plan, and compare it with a person's timing before you trust it.

## The tool

```bash
just materials
```

It opens every link of the materials (of shared blocks too), counts the words, code lines and video length of each
page and writes **only these numbers** to `materials.lock.json`; commit that file. No text of a page is stored. It
reports and exits with 1 on:

- `dead`: the page does not open;
- `moved`: it leads to another host, such as a sign-in page;
- `changed`: a number moved by more than a tenth. Read the page again, correct `why` and `checked`, then take the new
  numbers with `just materials --update`.

A page that the tool cannot count (a PDF, a video without a length, more than 5 MB) gets a warning: write `minutes`.
A rewrite that keeps the length is not noticed; `checked` is for your own look. The gate (`just check`) does not use
the network: it refuses a needed or optional material that has neither `minutes` nor counted numbers.

The tool treats a page as data from a stranger: `http` and `https` only, private and loopback addresses refused (also
after a redirect), size and time limited, no proxy of the environment.
