"""asm — keystone-backed x86-32 assembler for DEEP6 caves.

Replaces hand-encoding opcode bytes (`db(0x83, 0x3D); imm32(...)`) with real mnemonics + labels.
Keystone's LLVM MC backend resolves local labels within one assembly unit and auto-selects rel8/rel32,
so the two dominant error classes (wrong opcodes, out-of-range jumps) go away.

    from deep6lib import asm
    blob = asm.assemble('''
        cmp dword ptr [0x5d9288], 0
        jle skip
        mov byte ptr [SKIP_ALL], 1
      skip:
        ret
      SKIP_ALL: .byte 0
    ''', base_va=0x00DD0460)

`base_va` is where the blob will live: keystone computes rel32 for absolute `call 0xABS` targets
(engine functions) and resolves label-as-immediate (`mov edx, LBL`) to `base_va + offset`, so pass
the real cave VA (the merge's measure→alloc→rebuild already provides it).
"""
from __future__ import annotations

import keystone as _ks  # bundled copy, put on the path by deep6lib/__init__.py; see tools/re-tools-SETUP.md

_KS = _ks.Ks(_ks.KS_ARCH_X86, _ks.KS_MODE_32)


def assemble(code: str, base_va: int) -> bytes:
    """Assemble x86-32 `code` as if loaded at `base_va`; return the machine bytes.

    Raises ValueError with the offending source on a keystone error.
    """
    try:
        enc, _ = _KS.asm(code, base_va)
    except _ks.KsError as e:  # keystone raises with a statement index; surface the source
        raise ValueError(f"keystone error at base {base_va:#x}: {e}\n--- source ---\n{code}") from e
    if enc is None:
        raise ValueError(f"keystone produced no output at base {base_va:#x}\n--- source ---\n{code}")
    return bytes(enc)  # keystone-engine 0.9.2 returns list[int] -> bytes


# 0F 8x conditional-jump opcodes (second byte)
_JCC = {"jo": 0x80, "jno": 0x81, "jb": 0x82, "jae": 0x83, "je": 0x84, "jne": 0x85, "jz": 0x84,
        "jnz": 0x85, "jbe": 0x86, "ja": 0x87, "js": 0x88, "jns": 0x89, "jp": 0x8A, "jnp": 0x8B,
        "jl": 0x8C, "jge": 0x8D, "jle": 0x8E, "jg": 0x8F}
_jf_counter = 0


def force_jcc(mnem: str, label: str) -> str:
    """Emit a FORCED near (rel32) conditional jump to `label`, as an asm snippet.

    keystone auto-selects rel8 for close targets and offers no `near` override, so to reproduce a
    hand-rolled `jcc rel32` byte-for-byte we emit the `0F 8x` opcode + a `.long` label-relative
    displacement. Only needed when byte-identity with an existing rel32 jump matters — otherwise just
    write the mnemonic (`jle foo`) and let keystone pick the optimal width. The generated local label
    is unique per call (names don't affect output bytes, so this stays deterministic).
    """
    global _jf_counter
    cc = _JCC[mnem]
    _jf_counter += 1
    lbl = f".Lfjcc_{_jf_counter}"
    return f".byte 0x0f, {cc}\n{lbl}: .long {label} - {lbl} - 4"


def push_imm32(v: int) -> str:
    """Force `push imm32` (68 <imm32>), as an asm snippet. keystone picks the 2-byte imm8 form (6A)
    for small values; several engine call sites push dword args and the hand-rolled patchers used the
    5-byte imm32 form, so this reproduces it byte-for-byte (e.g. FillArea's height/colour args)."""
    return f".byte 0x68\n.long {v & 0xFFFFFFFF}"
