# "In the simplest words", and something to try

## The part

A quote in a lesson that starts with the heading in bold. It stands right after the hard idea. The page shows it closed;
on GitHub and in an editor it is a plain quote. It needs no script.

```markdown
> **In the simplest words**
>
> **Picture:** people in a queue, lined up from the shortest wait to the longest.
>
> **Example:** of 100 people, p95 is the wait of person 95: 95 waited that long or less.
>
> **Where the picture stops:** real requests do not wait in one line, and p95 says nothing about how bad the last 5 are.
```

| Language | Heading | The three parts |
| --- | --- | --- |
| `en` | In the simplest words | Picture, Example, Where the picture stops |
| `uk` | Найпростішими словами | Образ, Приклад, Де образ перестає бути правдою |
| `ru` | Самыми простыми словами | Образ, Пример, Где образ перестаёт быть верным |

`just check` refuses a part without one of the three, and warns when the languages have different numbers of parts.

## When to use it

- A newcomer's read stopped at this place, or a learner asked about it. Do not guess.
- The idea has one everyday picture that stays true long enough to help.

## When not

- The text is only unclear: rewrite the text instead.
- The stop is a missing word, command or step: teach it where it is needed.
- The only picture you find is false at the point that matters.
- Every block: a part that is everywhere gets skipped everywhere.

## One good, one bad

Good: the queue above. It names a thing the learner has stood in, gives numbers to check, and says what it hides.

Bad:

> **In the simplest words**
>
> **Picture:** p95 is like a speed limit.
>
> **Example:** a p95 of 2 seconds is fast.
>
> **Where the picture stops:** it is not exactly a limit.

A speed limit is a rule; p95 is a measurement, and 5 in 100 are over it by design. The example judges instead of
showing, and the last line names no place where the reader would go wrong.

## Something to try

Each block gives the learner one thing to do on the page before the explanation: predict, choose, move or change.
Use an exercise on the page (`task-<n>.yaml`), a stepping explainer (`explainer.yaml`) or a page the block names
(`pages`). The quiz at the end does not count. `just check` lists the blocks without one, as a warning.
