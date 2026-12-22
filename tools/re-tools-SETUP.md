# re-tools (vendored RE libraries)

The `re-tools/` directory holds vendored copies of the Python reverse-engineering
libraries used by the analysis scripts. It is **git-ignored** (large binaries, e.g.
`capstone.dll` ~7 MB, `keystone.dll` ~9 MB) and is **not** in the repo.

Vendored libraries:
- **capstone** (disassembler) — used by `disasm.py`, `gm-opcode-lengths.py`, etc.
- **pefile** (PE parser; also provides `peutils` + `ordlookup`) — used across the PE tooling.
- **keystone** (assembler) — backs `deep6lib/asm.py`; write x86 mnemonics
  with labels instead of hand-encoding bytes.

If `re-tools/` is missing, recreate it by installing the pinned versions:

```sh
pip install capstone==5.0.9 pefile==2024.8.26 keystone-engine==0.9.2
```

`pefile` also provides the `peutils` and `ordlookup` modules that the scripts import.

If you specifically need the vendored layout (a local `re-tools/` folder rather than a
site-packages install), install into that folder:

```sh
pip install --target tools/re-tools capstone==5.0.9 pefile==2024.8.26 keystone-engine==0.9.2
```

## keystone usage note

`keystone-engine` 0.9.2 returns a **`list` of ints** from `Ks.asm()`, not `bytes` — wrap with
`bytes(enc)` in the `asm.py` wrapper. The LLVM MC backend supports local labels and auto rel8/rel32
selection; pass the cave's base VA so absolute engine calls (`call 0x425114`) get the correct rel32:

```py
from keystone import Ks, KS_ARCH_X86, KS_MODE_32
ks = Ks(KS_ARCH_X86, KS_MODE_32)
enc, _ = ks.asm("push 0x0F; call 0x425114; ret", 0xDD0000)
blob = bytes(enc)   # <-- list -> bytes
```
