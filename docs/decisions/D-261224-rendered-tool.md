---
id: D-261224-rendered-tool
status: accepted
date: 2026-12-24
reopen_when: courses can call the tool from this repository in their CI, so a rendered copy is no longer needed
---

# A course carries a rendered copy of the tool

## Context

A course needs the check and the site build on a learner's machine and in its own CI. The same files can also be run
as the `course` command from this repository.

## Drivers

- A course must build with nothing but its own files.
- A change of the tool must reach a course as a diff somebody reads.

## Considered options

| Option | For | Against |
| --- | --- | --- |
| 1. render the tool into each course | self-contained; pinned by `_commit` | many copies |
| 2. call the command at a pinned commit | one copy | CI needs access to this repository |

## Decision

Option 1, while this repository is private.

## Consequences

Courses take tool fixes with `copier update`.
