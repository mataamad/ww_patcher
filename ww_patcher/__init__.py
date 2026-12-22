"""ww_patcher — prototype feature-toggle patcher for Wizards & Warriors.

PROTOTYPE SCOPE (see 27-patcher-tool-plan.md): patch our own fixes, individually on/off, onto the
most-recent GOG build (1.0b hotfix2, sha bff2964a…), with backup-and-replace. No 1.0b overlay, no
Ross/Ludmeister, no normalization (base == our canonical target). Each feature occupies a CONSTANT
slot in the D6PATCH section so it can be toggled without shifting any other feature's bytes.

This is the dev-side/Python engine. The eventual end-user client is native (Win98/XP) and will
consume a pre-baked manifest emitted from this same layout — see the plan §11.
"""

__version__ = "0.1.0-prototype"
