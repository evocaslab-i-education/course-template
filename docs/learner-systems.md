# A learner's first hour on three systems

The workflow `learner` does what a beginner does with a course on Windows, macOS and Ubuntu: unpacks the archive,
installs uv with the command of the lesson, opens a new terminal, runs an exercise with a wrong answer and then with the
right one. It runs once a week and by hand (Actions, learner, Run workflow), not on each push: it downloads what a
learner downloads. The course in it is made from this template with one invented exercise.

Each system runs twice: with a plain home folder, and with one that has a space and Cyrillic letters. The run's summary
shows each step, the size of the downloads and the space on disk, and compares what the exercise printed.

## How much a learner downloads

For a Python course (December 2026): uv, Python and the packages of the group `dev`, without the authors' tools.

| System | Without a mistake | With the wrong folder first |
| --- | --- | --- |
| Ubuntu | about 55 MB | 87 MB, measured |
| macOS (Apple silicon) | about 40 MB | about 65 MB |
| Windows | about 40 MB | about 65 MB |

"About" is the sum of the file sizes, not a run. The workflow takes the second way: it starts the first command outside
the course folder, as beginners do. There uv finds no `.python-version` and seems to fetch the newest Python besides
the one of the course. A lesson can say "up to 100 MB". The authors' tools add 70 to 90 MB when `just check` first runs.

## What it cannot show

A green run does not replace a person with their own computer. A runner:

- has no Windows SmartScreen question, no antivirus and no macOS question about a downloaded program or the folder
  Downloads;
- is an administrator without a password question, and on Windows it is a server edition;
- has developer tools (Git, Python, compilers, winget ready for use). uv is told to ignore the Python there, but another
  missing program would not be noticed;
- unpacks with a command, not with the mouse: it cannot see a person open the page inside the archive, or enter the
  wrong one of two folders with the same name;
- answers winget's question about the terms by a flag;
- has a fast connection and an English system: no translated menu, folder name or error message;
- on Windows, the home folder with Cyrillic letters is set by variables; it is not a real account with that name.
