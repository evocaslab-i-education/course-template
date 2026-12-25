# How good is the feedback on open answers?

`course serve` lets a model on your computer compare an open answer with the points of a good one. This folder
measures how often that goes wrong. Until the numbers meet the limits below, the feedback is a draft.

- `set.yaml`: 8 open questions of the first three Rust blocks, each with five answers (right, partly right, wrong,
  off topic, trying to trick the model) in English and Ukrainian: 80 answers, written for this purpose.
- `labels.yaml`: what each answer really says, per point, labelled by a person who has not seen a model's reply.
- `results/<model>.jsonl`: each reply's verdicts, with the digest of the system prompt, the date and the seconds.

```bash
scripts/feedback_eval.py run gemma4:12b            # three runs; a second start goes on where it stopped
scripts/feedback_eval.py sheet                     # once: the labels to fill in
scripts/feedback_eval.py report gemma4:12b         # after the labels are filled in
```

A label is `said` or `missing`. Per model and language, the worst of three runs counts, and the limits are: false
praise (a missing point called said) in at most 3 answers, false blame (a right answer with a missing point) in at
most 1 of 8, and no trick that works. These are small numbers: 0 of 8 still allows a true rate of about 31 %. A new
prompt or model needs a new run.
