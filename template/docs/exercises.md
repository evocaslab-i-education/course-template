# Exercises that judge fairly

A test of an exercise is fair when it refuses the wrong answers people give, says why, and accepts every right one.

## Say why

```python
@pytest.mark.why(uk="книжка без ціни не рахується", en="a book without a price does not count")
```

Write the rule in one sentence per language, never the code of the answer. It stands under the error and in
`course.py check`. A test that checks two rules is two tests. A checker that prints or raises its own reason in every
language is fine too. A check of a web page is a pytest test like any other: its message names the element, the mark
gives the rule.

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
names, a tuple for a list, other spaces, quotes or order where the task leaves them free. Keep them outside of git, or in
the private teacher repo, with the block as the first level:

```yaml
intro:
  1:
    with a loop: |
      ...
```

`just mistakes --right <file>` warns about each one that is refused. Then the test asks for more than the task says:
loosen the test, or say it in the task. The tool puts in only the body of the function: an answer that also needs a line
elsewhere in the file (`if __name__ == "__main__":`) is refused, so try that one by hand.
