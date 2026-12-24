# Contributing

This is a small project with one maintainer: there is no service level agreement, a first answer is meant to come
within 7 days, and a closed issue is not a verdict on you. Forks are welcome.

## Set up and check

Install the tools of [needs.yaml](needs.yaml), then run the full gate:

```bash
just check
```

The working rules are in [AGENTS.md](AGENTS.md). Open an issue before a large change.

## Pull requests

- A file under `template/` reaches every course on `copier update`: say what a course author will see change.
- A teaching text of the template changes in `uk.md` and `en.md` together.
- Do not send solutions to exercises, student data or text copied from a course or book.
- Sign off every commit with `git commit -s`: with it you certify the
  [Developer Certificate of Origin 1.1](https://developercertificate.org/). There is no contributor agreement.
- Say if an AI tool wrote part of the change, and submit only what you understand.
