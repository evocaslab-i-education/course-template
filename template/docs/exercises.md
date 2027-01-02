# Exercises that judge fairly

A test of an exercise is fair when it refuses the wrong answers people give, says why, and accepts every right one.

## Say why

```python
@pytest.mark.why(uk="книжка без ціни не рахується", en="a book without a price does not count")
```

Write the rule in one sentence per language, never the code of the answer. It stands under the error and in
`course.py check`. A test that checks two rules is two tests. A checker that prints or raises its own reason in every
language is fine too. A check of a web page is a pytest test like any other: its message names the element, the mark
gives the rule. A message in two languages is written `UA: … EN: …`; `course.py check` shows the half of the learner's
language.

## When the learner writes the test

`tools/judge.py` runs the learner's test on a correct program, where it must pass, and on wrong ones, where it must
fail. The learner reads which mistake the test let through, or that it asks for more than was promised:

```python
from judge import Right, Wrong, judge


def test_exercise_1_products() -> None:
    judge(
        ex_shop_exercise.test_products,  # the learner's test, which calls `products` of shop.py
        products,
        [Wrong("it loses the last product", loses_one), Wrong("it repeats a product", repeats_one)],
        also_right=[Right("it returns them in another order", from_z_to_a)],
    )
```

- Three wrong programs or more, each a mistake that people make, named without the input that shows it.
- **`also_right` for each choice that the task leaves free** (order, wording, type): without it an exact test passes
  here and breaks at the first harmless change.
- A wrong program never calls the real one by its name: the judge has replaced that name.
- `tmp_path=tmp_path` and `capsys=capsys` let the learner's test use these fixtures; `replaces=` names the program that
  the learner sees when it has a bug on purpose.

## The time limit

`course.py check` gives one test 10 seconds, then stops the program and says where it was. A block whose tests need
longer says so in `course.yaml`: `check_seconds: 60`. A test that types for the learner replaces `input` itself.

## Find wrong answers that people give

Record two or more per exercise in `mistakes.yaml` of the block, each with the mistake in words and the body of the
function:

```yaml
format: mistakes/1
exercises:
  1:
    counts a book without a price as 0: |
      return sum(book.price or 0 for book in books) / len(books)
```

- Read the task as a hurried learner and do only what its first sentence says.
- Take the examples of the task and write code that fits only them: a fixed value, the first item, no empty list.
- Use what the lesson warns about: `<` for `<=`, printing for returning, changing the list you were given.
- Take real answers from lessons, without names, and rewrite them.

Never record a right answer: this file is public. `just mistakes` warns about a mistake that passes. Then add a case to
the test, or a line to the task if the learner could not know the rule.

## Try right answers in another style

For each exercise write two right answers unlike your own: a loop for a comprehension, another library function, other
names, a tuple for a list, other spaces, quotes or order where the task leaves them free. Keep them
outside this repository, with the block as the first level:

```yaml
intro:
  1:
    with a loop: |
      ...
```

`just mistakes --right <file>` warns about each one that is refused. Then the test asks for more than the task says:
loosen the test, or say it in the task. The tool puts in only the body of the function: an answer that also needs a line
elsewhere in the file (`if __name__ == "__main__":`) is refused, so try that one by hand.

## When changing data does not help

Exercises on a page ([tasks.md](tasks.md)) can draw new values at each try. Keep fixed data when:

- the point is one story or one text that the learner reads closely;
- the answer is a judgement: whether a sentence leads, what a person needs;
- the cases are few and each one teaches something of its own (the edge, the empty list);
- learners have to discuss the same numbers together.

New values help when the method is the point and there are many honest cases: conversion, a median, a search, which
rule covers a case. Changing data does not stop copying: the answers and the rules are in the page.
