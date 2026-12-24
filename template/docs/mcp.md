# The course as tools of an AI client

`just mcp` (`course.py mcp`) is a [Model Context Protocol](https://modelcontextprotocol.io) server over stdio. It
gives an AI client, such as one inside an editor, the blocks of this course, its hints one at a time and its quiz
questions. It offers tools only.

## Set it up

`just mcp --setup` (`--lang uk` or `--lang en`) prints the configuration for your client. The client starts the server
itself with `uv`; do not put `just` in between, since only the server may write to its output.

**Who sees what you type:** the model is the one of your client. It may be hosted: then its company sees what you
type, your answers included. The server itself opens no connection.

## Tools

| Tool | What it returns |
| --- | --- |
| `list_blocks` | the blocks of this course, with the number of exercises with hints and of questions |
| `read_block` | the text of one block |
| `next_hint` | one hint of one exercise; `given` says how many you already have |
| `list_questions` | the questions of a block |
| `get_question` | one question, without its answer |
| `submit_answer` | records your try, then gives the verdict of the code and the answer |

## What the server keeps to

- No tool shows an answer or its explanation before a try is written to `build/course-progress.json`. The verdict of
  `choice`, `line`, `order` and `output` questions comes from code. The first try of a day is the one that counts.
- An `open` question is never judged or counted: a model's opinion is not knowing. Rate it yourself on the site.
- The file has the form that the site exports (`course-progress/2`): import it on the site. Your typed words are not
  kept in it. A try made here is marked `"via": "mcp"`, since a client's model sent it. A file that cannot be read
  is left as it is; a lock file beside it keeps two servers from losing a try.
- It reads only the blocks that `course.yaml` declares, in this course folder (blocks of other courses are not
  served), and writes only that file.
- Course text is returned between `<data>` markers: material, not instructions.
- A hint, question or text that holds the solution of an exercise is not returned.

## Limits

The server controls only what its tools return. The client's model can write a solution itself, answer a question in
your place (that try then counts as yours), or read the files of the course by other means of the client.

## Protocol

Revision 2026-07-28 (`server/discover`, the version in `_meta` of each request) and the `initialize` handshake of
2025-11-25, 2025-06-18 and 2024-11-05. To try the tools by hand:

```bash
npx @modelcontextprotocol/inspector --cli uv run --quiet --script tools/course.py mcp --method tools/list
```
