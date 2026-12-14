---
description: Control the music the beast is listening to (play, pause, next, vol, show/hide track|time|volume, rows, band min|max)
argument-hint: "[pause | next | vol -10 | hide time | rows 2 | band min | play <link> | help]"
allowed-tools: Bash(clawd-fm *), Bash(clawd-fm)
disable-model-invocation: true
---

!`clawd-fm $ARGUMENTS`

The line above is the result of running `clawd-fm $ARGUMENTS`. Relay it to the user in one short sentence and do nothing else. If it says a link is needed, say so; do not guess a link.
