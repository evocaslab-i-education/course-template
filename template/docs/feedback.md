# Reports and suggestions from learners

Every lesson page of a public course (`visibility: public` in `course.yaml`) ends with "Report or suggest ·
Повідомити або запропонувати". It opens the issue form [lesson.yml](../.github/ISSUE_TEMPLATE/lesson.yml) of the course
repository, with the lesson, its version and the page already filled in. A private course has no link.

| Key of `course.yaml` | What it does |
| --- | --- |
| `repository` | `<owner>/<name>` on GitHub; without it, `owner` and `name` of `.copier-answers.yml` |
| `site` | the published address: the form then names the complete page |
| `feedback_email` | adds "By e-mail" for a learner without a GitHub account; no address, no link |

`check` asks a public course for `site`, `title`, `description`, `licence` and a repository.

The issues are public: the form asks the writer not to name other people. Do not copy a learner's e-mail into an issue;
write the point in your own words.
