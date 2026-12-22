# Action modes

[`decompiled/action-mode.c`](decompiled/action-mode.c) is a readable C version of the code that sets and uses each
character's action mode (fight, cast, talk and so on). The findings, the table of modes and what the skip buttons use
them for are in [doc 28](../../28-action-modes-and-skip-button-gating.md).

The comments in the C file were written while the skip buttons were still three separate patches. They have since been
replaced by [`scripts/apply-dialogue-skip.py`](../../scripts/apply-dialogue-skip.py).
