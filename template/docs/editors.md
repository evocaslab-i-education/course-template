# Exercises from your editor

One command does the work; the buttons of the editors only call it. It needs `uv`, and `cargo` for Rust.

```bash
uv run --script tools/course.py next
uv run --script tools/course.py check intro/1
uv run --script tools/course.py hint intro/1
```

An exercise is `<block>`, `<block>/<number>` or a file of a block. `check` runs its tests, names the file and line where
it stopped and shows the first hint; `hint` shows one hint more each time, never the solution. `--saved` takes the
exercise file that you saved last.

Results and shown hints are written to `build/course-progress.json`, the file that the course site imports. The site
keeps the results of exercises but does not show them yet.

| Editor | Check | Hint and next |
| --- | --- | --- |
| VS Code | open the exercise, **Run Build Task** (Ctrl+Shift+B, on macOS Shift+Cmd+B) | **Run Task**, `course: ...` |
| Zed | open the exercise, **task: spawn**, `course: check this exercise`; or the run mark beside a test | **task: spawn** |
| JetBrains IDEs | save the exercise, then run `Course: check the exercise saved last` | the two other `Course: ...` configurations |

VS Code offers the recommended extensions when you open the folder. The JetBrains configurations need the Shell Script
plugin; the IDE asks for it if it is off.
