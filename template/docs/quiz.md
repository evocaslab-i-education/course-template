# Writing quiz choices

For authors and agents: the choices of one question have similar length and detail; never pad the right answer. A
learner must not find it because it is the longest or the shortest one. Change the wrong choices, and keep every text
short and plain.

## The check

`just check` prints, per language, in how many questions the right choice is strictly the longest and strictly the
shortest (in characters). It counts the `choice` questions with one right choice, in the course's own blocks.

Each of the two shares has to stay under 50 %. With 20 counted questions or more, a share at or over the limit is a
warning that names the questions with the largest difference first. With fewer, the shares are only shown.

Once a course is under the limit, it can refuse a return, in `course.yaml`:

```yaml
quiz_length: {fail: true}   # optional: limit: 50
```
