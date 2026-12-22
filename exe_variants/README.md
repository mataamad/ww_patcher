# Put your game exe here

Copy `deep6.exe` from a GOG install of Wizards & Warriors (1.0b hotfix2) to:

    exe_variants/deep6-gog-1.0b-hotfix2.exe

It must be the original, unpatched file: 2,304,147 bytes, SHA-256
`bff2964ab38c21f333486fdb6dc0319573d0a0f7756777c15df424ba124ecf6c`.

```powershell
(Get-FileHash exe_variants\deep6-gog-1.0b-hotfix2.exe).Hash
```

Exes in this repo are git-ignored. `scripts/phase1-function-diff.py` compares two other builds, which you
only need for that:

| file name | build | SHA-256 |
|---|---|---|
| `deep6-retail-disc1.exe` | original retail disc | `43e9d16ccbba7d617c5484b32cbf7f25e047882860d081e792e9033a7f5de708` |
| `deep6-hp-patch-1.00.exe` | official Patch 1.00 | `0bd076969fd9ab78c74cb6a31972c892e67a2b0dcd7fd97721660fa2d58f27c3` |

Docs that mention `deep6-nocd-hotfix2.exe` mean the GOG exe: the two files are byte-identical.
