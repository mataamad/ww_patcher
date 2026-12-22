# tools/ — vendored binaries (Ghidra, JDK, RE libraries)

Ghidra (run headless), a JDK for it, and the Python libraries. These are
large binaries kept in the working tree so the RE pipeline is reproducible. All three folders below
are **git-ignored** — commit only `fetch-tools.py`, the wrappers, and the READMEs; reproduce the
binaries with the fetch step for each.

| Tool | Pinned version | Folder | Size | Fetch |
|---|---|---|---|---|
| Ghidra (public) | **12.1.2** (`ghidra_12.1.2_PUBLIC_20260605`) | `ghidra_12.1.2_PUBLIC/` | ~884 MB | `fetch-tools.py` |
| Eclipse Temurin JDK | **21.0.11+10** (x64, Windows) | `jdk-21.0.11+10/` | ~329 MB | `fetch-tools.py` |
| capstone + pefile + keystone | see `re-tools-SETUP.md` | `re-tools/` | ~30 MB | `pip install --target` (see that doc) |

> **re-tools/** holds the Python RE libraries: **capstone** (disassembler), **pefile** (PE parser),
> and **keystone** (assembler, task 1b). The analysis scripts auto-add `tools/re-tools` to
> `sys.path`. See `re-tools-SETUP.md` for the pinned versions + keystone usage notes.

## Why a bundled JDK

Ghidra 12.x requires a **JDK 21** runtime. The build box ships **Java 8** (and `JAVA_HOME` is
unset), which cannot run Ghidra. Rather than change the system Java, we bundle Temurin JDK 21 and
point Ghidra at it via the wrappers below. Nothing else on the box is affected.

## Running headless

Use a wrapper — it forces `JAVA_HOME` to the bundled JDK, then forwards all args to
`support/analyzeHeadless.bat`:

```powershell
# PowerShell (owner default)
.\tools\ghidra-headless.ps1 <project_dir> <project_name> [analyzeHeadless args...]
```
```sh
# Bash tool / scripts / agents
tools/ghidra-headless.sh <project_dir> <project_name> [analyzeHeadless args...]
```

Example — import the pristine base exe into a fresh project and auto-analyze:

```powershell
.\tools\ghidra-headless.ps1 .\ghidra-projects deep6 -import .\exe_variants\deep6-gog-1.0b-hotfix2.exe
```

Manual invocation without the wrapper: set `JAVA_HOME` to the bundled JDK first, e.g.
`$env:JAVA_HOME = "$PWD\tools\jdk-21.0.11+10"`.

## Re-fetching (if the folders are missing / gitignored)

```sh
python tools/fetch-tools.py            # downloads + extracts whatever is missing
python tools/fetch-tools.py --force    # re-download everything
```

Download sizes: Ghidra zip 572,803,866 B; JDK zip 205,073,954 B (both verified against the
release-reported sizes by `fetch-tools.py`).
