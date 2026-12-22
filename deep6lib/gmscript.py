"""gmscript: the two dialogue-script containers and their VMs. One decoder for every script tool.

  GM  VM: GMExecuteCode_ 0x54c834, dispatch 0x54c724 (ops 0x00-0x35), operands GMEvalExpr_ 0x54bc1c
          (types 0x00-0x1e). GMDATA.PAK, loaded by GMLoadCode_ 0x54f1e4. Town guilds and shops.
  NPC VM: ExecuteCode_ 0x4aa258, dispatch 0x4aa100 (ops 0x00-0x47), operands 0x4a8af4 (types 0x00-0x24).
          NPCDATA.PAK, loaded by NPCLoadCode_ 0x4ad54c. NPCs in the wild.

Same container and the same IF/GOTO grammar, different opcode numbers and lengths. The lengths come from
the exe (scripts/gm-opcode-lengths.py); see analysis/scripts-dump/README.md.

A script is named by its directory index in the PAK. Its strings sit a fixed distance further on, as in the
loader; pairing the n-th script with the n-th strings block gives each town its neighbour's text.
"""
from __future__ import annotations

import struct
from collections import Counter
from pathlib import Path

GAME = Path("C:/Games/Wizards and Warriors")

# ---- exe-derived operand-evaluator length tables (bytes consumed by each type) ----
# GM GMEvalExpr_ (dispatch 0x54bba0).
GM_OPTYPE = {0x00:2,0x01:2,0x02:2,0x03:2,0x04:2,0x05:2,0x06:2,0x07:2,0x08:4,0x09:4,
             0x0a:4,0x0b:2,0x0c:2,0x0d:2,0x0e:0,0x0f:0,0x10:6,0x11:2,0x12:4,0x13:0,
             0x14:0,0x15:2,0x16:0,0x17:4,0x18:2,0x19:2,0x1a:2,0x1b:2,0x1c:4,0x1d:2,0x1e:2}
# NPC operand-eval (dispatch 0x4a8a60), 37 types.
NPC_OPTYPE = {0x00:2,0x01:2,0x02:2,0x03:2,0x04:2,0x05:2,0x06:2,0x07:2,0x08:4,0x09:2,
              0x0a:4,0x0b:2,0x0c:2,0x0d:2,0x0e:0,0x0f:0,0x10:4,0x11:0,0x12:2,0x13:0,
              0x14:2,0x15:0,0x16:0,0x17:0,0x18:0,0x19:2,0x1a:2,0x1b:2,0x1c:2,0x1d:0,
              0x1e:2,0x1f:2,0x20:4,0x21:4,0x22:4,0x23:4,0x24:2}

# ---- main-opcode FIXED operand lengths (bytes after the opcode byte) ----
# Compound opcodes (IF/IFNOT 0x03/0x04, GOTO 0x07, SETIDX 0x0b) are computed by the
# shared condition grammar, NOT taken from here. Values for the remaining opcodes are
# the exe-derived fixed prefix; for opcodes that embed a trailing operand ("+T" in the
# derivation) the value below is the empirically-validated effective length (the operand
# is in practice a fixed 2-byte selector). See --measure for the target-consistency check.
GM_MAIN = {0x00:0,0x01:0,0x02:0,0x05:0,0x06:0,0x08:2,0x09:1,0x0a:3,0x0c:2,0x0d:2,
           0x0e:2,0x0f:2,0x10:4,0x11:3,0x12:4,0x13:6,0x14:6,0x15:6,0x16:8,0x17:4,
           0x18:8,0x19:2,0x1a:2,0x1b:6,0x1c:0,0x1d:0,0x1e:2,0x1f:0,0x20:4,0x21:4,
           0x22:0,0x23:6,0x24:8,0x25:8,0x26:0,0x27:4,0x28:6,0x29:2,0x2a:2,0x2b:0,
           0x2c:2,0x2d:2,0x2e:4,0x2f:2,0x30:4,0x31:4,0x32:4,0x33:6,0x34:4,0x35:4}
# NPC main opcodes 0x00-0x47 (exe-derived fixed prefixes). +T tails handled in instr_len.
NPC_MAIN = {0x00:0,0x01:0,0x02:0,0x05:0,0x06:0,0x08:2,0x09:2,0x0a:3,0x0c:2,0x0d:2,
            0x0e:2,0x0f:2,0x10:4,0x11:2,0x12:0,0x13:0,0x14:0,0x15:0,0x16:0,0x17:0,
            0x18:3,0x19:4,0x1a:4,0x1b:6,0x1c:8,0x1d:6,0x1e:4,0x1f:6,0x20:2,0x21:0,
            0x22:2,0x23:4,0x24:0,0x25:4,0x26:2,0x27:2,0x28:2,0x29:0,0x2a:2,0x2b:0,
            0x2c:4,0x2d:1,0x2e:0,0x2f:4,0x30:4,0x31:2,0x32:2,0x33:0,0x34:0,0x35:6,
            0x36:6,0x37:8,0x38:6,0x39:6,0x3a:2,0x3b:0,0x3c:4,0x3d:2,0x3e:2,0x3f:0,
            0x40:4,0x41:8,0x42:4,0x43:2,0x44:4,0x45:2,0x46:2,0x47:4}
# Corrections to the raw exe derivation, verified against handlers + a corpus gap-minimization sweep:
#  * 0x09 = 2 not 5: the derivation over-counts the RESPONSE-slot opcode (same over-count as GM 0x09).
#  * +T opcodes carry a value substructure (c-selector + inline word / operand) after a fixed word
#    prefix; the derivation folds the value bytes into "fixed", so these hold the true prefix-before-
#    value: 0x1c=4 (was 8), 0x43=2 (was 4), 0x2d=1 (was 2). Together these take NPCDATA to 2 gaps.
NPC_MAIN[0x1c] = 4
# NPC opcodes whose exe derivation showed a trailing operand-eval call (+T): their true
# length = fixed prefix + a GMEvalExpr-style operand. Modeled in instr_len.
NPC_TPLUS = {0x0b,0x1c,0x1e,0x1f,0x2d,0x2f,0x30,0x37,0x38,0x39,0x43,0x44}

GM_NAMES = {0x01:"YIELD",0x03:"IF",0x04:"IFNOT",0x07:"GOTO",0x08:"RESPONSE",0x09:"RESPONSE9",
            0x0b:"SETIDX",0x0c:"MERGE_ITEM",0x0d:"GIVE_ITEM",0x0e:"GIVE_GOLD",0x0f:"TAKE_GOLD",
            0x11:"OP11",0x19:"MESSAGE",0x22:"RELEASE",0x23:"SET_JRNL",0x24:"JRNL_ADD",0x25:"JRNL_SUB",
            0x2a:"JOURNAL",0x2b:"RWD",0x2e:"HAVE_EQUIP",0x2f:"SET_RWD"}
# NPC opcode names. 0x18 REPLY registers a reply/topic *jump target* (word operand). Semantics
# reversed from the ExecuteCode_ handlers — full census + confidence in analysis/scripts-dump/notes/npc-opcodes.md.
# ([G]-confidence helper-call opcodes get neutral CALL_xxxx/ENT_nn names, not speculative meanings.)
NPC_NAMES = {0x00:"BAD",0x01:"YIELD",0x02:"BAD",0x03:"IF",0x04:"IFNOT",0x05:"BAD",0x06:"BAD",
             0x07:"GOTO",0x08:"RESPONSE",0x09:"RESP_SLOT",0x0a:"SET_G6618",0x0b:"SETIDX",
             0x0c:"GIVE_ITEM",0x0f:"PC_GOLD",0x10:"NOP",0x14:"CONV_INIT",0x15:"SET_V64",0x16:"NOP",
             0x18:"REPLY",0x1a:"NPC_REGS",0x1b:"REG2",0x1c:"PCJRNL_WR",0x1d:"NPC_REGS",0x20:"KEYWORD",
             0x21:"ADD_REPLY",0x22:"SET_V64",0x23:"NPC_REGS",0x24:"CLEAR_REPLIES",0x25:"NPC_MOVE",
             0x26:"ENTITY_ACT",0x27:"ENT_SETB",0x28:"SET_EBIT",0x29:"CLR_TGT",0x2a:"NPC_CASTFX",
             0x2b:"NPC_GAG",0x2c:"NPC_FINDTGT",0x2d:"SET_IDXV",0x2f:"ADD_V24",0x30:"ADD_V24",
             0x31:"GIVE_ITEM2",0x32:"ENT_SETB",0x33:"KILLMSGQ",0x34:"DMG_MONS",0x3a:"SET_V66",
             0x3b:"NPC_TRADE",0x3c:"CLR_V9C",0x3d:"SET_VE8",0x3e:"SET_VEC",0x3f:"CHK_PCLIST",
             0x40:"NPC_REGS",0x41:"NPC_REGS",0x42:"TAKE_ITEM",0x43:"JRNL_WR",0x45:"ENT_SETB",
             0x46:"PC_GOLD2",0x47:"SET_GBIT"}
# Opcodes whose operand embeds a word jump-target (@ip+2) the walker should follow as code:
# NPC REPLY 0x18 and GM OP11 0x11 both register a reply/topic branch offset.
NPC_JUMP_OPS = {0x18}
GM_JUMP_OPS = {0x11}
CMP = {0:"==",1:"!=",2:"<",3:">"}


# Code-block dir index -> strings-block dir index offsets (from the loaders):
#  GM   (GMLoadCode_):  one strings table at code_dir + 32.
#  NPC  (NPCLoadCode_): TWO parallel id-indexed tables (0x906664/0x906b64/0x907064) => the RESPONSE
#    strings block is at code_dir + 160 and the KEYWORD strings block at code_dir + 320.
class VM:
    def __init__(self, optype, main, tplus, names, max_op, max_type, string_ops, has_setidx, jump_ops,
                 str_off, str2_off=None, menu_op=None):
        self.optype = optype; self.main = main; self.tplus = tplus
        self.names = names; self.max_op = max_op; self.max_type = max_type
        self.string_ops = string_ops; self.has_setidx = has_setidx; self.jump_ops = jump_ops
        self.str_off = str_off; self.str2_off = str2_off
        self.menu_op = menu_op            # inline reply-menu opcode (GM RESPONSE9 0x09) whose embedded
                                          # target words are reply-branch entry points to seed
    def tlen(self, t):
        return self.optype.get(t, 2)

# GM journal-write opcodes 0x23/0x24/0x25 share one handler shape:
#   op | pcSel(word) | key(word, <0x100) | value-substructure(c-selector + inline word / operand)
# so they are +T with a 4-byte fixed prefix (pcSel + key), NOT the raw derived fixed length.
# (pcSel -1 ⇒ gmCtxPC, -2 ⇒ whole party, else PC index; writes PCjournal[pc*0x27f8 + key] = value.)
GM_TPLUS = {0x23, 0x24, 0x25, 0x33}
GM_MAIN[0x23] = GM_MAIN[0x24] = GM_MAIN[0x25] = 4
GM_MAIN[0x33] = 2   # 0x33 is also +T (value-substructure after a 2-byte prefix); prefix verified by sweep
# (0x15/0x29/0x34 are +T per the exe too but appear rarely and decode fine as their fixed lengths;
#  left fixed to avoid speculative changes — revisit if a script that uses them desyncs.)
# string_ops maps a string-referencing opcode to which table it indexes ('s1' RESPONSE / 's2' KEYWORD).
GMVM = VM(GM_OPTYPE, GM_MAIN, GM_TPLUS, GM_NAMES, 0x35, 0x1e,
          {0x08:'s1',0x09:'s1',0x19:'s1',0x2a:'s1'}, True, GM_JUMP_OPS, str_off=32, menu_op=0x09)
NPCVM = VM(NPC_OPTYPE, NPC_MAIN, NPC_TPLUS, NPC_NAMES, 0x47, 0x24,
           {0x08:'s1',0x20:'s2'}, True, NPC_JUMP_OPS, str_off=160, str2_off=320)


def value_len(vm, b, q):
    """Shared 'value operand' substructure at q: selector c, then c==0 -> inline word,
    c==1 -> operand-type byte + its operand."""
    c = b[q]
    if c == 0: return 3
    if c == 1: return 2 + vm.tlen(b[q + 1])
    raise ValueError(f"value-selector c={c} @+{q:#x}")

def cond_len(vm, b, p):
    q = p + 1; a = b[q]; q += 1 + vm.tlen(a); q += 1
    return (q - p) + value_len(vm, b, q)

def setidx_len(vm, b, p):
    q = p + 1 + 2
    return (q - p) + value_len(vm, b, q)

def instr_len(vm, b, p):
    op = b[p]
    if op > vm.max_op: raise ValueError(f"opcode {op:#x} > max {vm.max_op:#x} (desync)")
    if op == 0x07: return 3
    if op in (0x03, 0x04): return cond_len(vm, b, p)
    if op == 0x0b and vm.has_setidx: return setidx_len(vm, b, p)
    L = vm.main.get(op)
    if L is None: raise ValueError(f"opcode {op:#x} has no length")
    if op in vm.tplus:
        # fixed prefix, then a value substructure (selector + inline/operand)
        return 1 + L + value_len(vm, b, p + 1 + L)
    return 1 + L


def _decodes_clean(vm, block, start, n=4):
    """True if a recursive-descent from `start` yields >=n instrs with no decode error,
    terminating at a plausible handler end (GOTO/YIELD/RELEASE/RWD/stop). Used to validate a
    candidate reply-target before seeding it, so seeding can never introduce a decode gap."""
    ip = start; cnt = 0
    while 0 <= ip < len(block) and cnt < n:
        op = block[ip]
        try:
            L = instr_len(vm, block, ip)
        except (ValueError, IndexError):
            return False
        cnt += 1
        if op in (0x07, 0x01, 0x22, 0x2b):        # GOTO / YIELD / RELEASE / RWD -> plausible end
            return True
        if op in (0x00, 0x02, 0x05, 0x06, 0x1f):  # stop opcodes
            return cnt >= 2
        ip += L
    return cnt >= n


def walk(vm, block, raw_seed=True, reply_seed=True):
    """Recursive-descent following real control flow: GOTO, IF fall-through + skip,
    and reply/topic jump-ops (REPLY/OP11, whose word operand is a branch offset).
    raw_seed additionally byte-scans for stray GOTO targets. reply_seed then folds in the
    reply-branch handlers reached only through the reply UI: for each inline reply menu
    (vm.menu_op = GM RESPONSE9 0x09) it scans the menu's embedded target words and seeds any
    that decode cleanly (validated, so no new gaps) — this is where quest-accept / shop-topic
    handlers live. See analysis/scripts-dump/notes/reply-dispatch.md."""
    seen = {}; ops = Counter(); errors = []
    stack = [0]
    def run():
        while stack:
            ip = stack.pop()
            if ip in seen or ip < 0 or ip >= len(block): continue
            op = block[ip]
            try:
                L = instr_len(vm, block, ip)
            except (ValueError, IndexError) as e:
                seen[ip] = (0, op, str(e)); errors.append((ip, op)); continue
            seen[ip] = (L, op, None); ops[op] += 1
            if op == 0x07:
                stack.append(struct.unpack_from("<H", block, ip + 1)[0])
            elif op in (0x03, 0x04):
                stack.append(ip + L); stack.append(ip + L + 3)
            elif op in vm.jump_ops:                       # REPLY/OP11: follow the word target + fall through
                t = struct.unpack_from("<H", block, ip + 2)[0]
                if 0 <= t < len(block): stack.append(t)
                stack.append(ip + L)
            elif op in (0x00, 0x02, 0x05, 0x06, 0x1f):
                pass
            else:
                stack.append(ip + L)
    run()
    if raw_seed:
        for p in range(len(block) - 3):
            if block[p] == 0x07:
                t = struct.unpack_from('<H', block, p + 1)[0]
                if 0 <= t < len(block) and t not in seen: stack.append(t)
        run()
    if reply_seed and vm.menu_op is not None:
        # for each reached inline reply menu, validated-seed its embedded target words
        for ip in [ip for ip, (L, op, err) in list(seen.items()) if not err and op == vm.menu_op]:
            for k in range(2, 60):
                q = ip + k
                if q + 1 >= len(block): break
                w = struct.unpack_from("<H", block, q)[0]
                if 0 < w < len(block) and w not in seen and block[w] <= vm.max_op \
                        and _decodes_clean(vm, block, w):
                    stack.append(w)
        run()
    return seen, ops, errors


def describe(vm, b, ip, L, op, s1, s2=None):
    nm = vm.names.get(op, f"op_{op:02x}")
    extra = ""
    if op == 0x07:
        extra = f" -> +{struct.unpack_from('<H', b, ip+1)[0]:#06x}"
    elif op in (0x03, 0x04):
        a = b[ip + 1]; q = ip + 2 + vm.tlen(a); sel = b[q]; c = b[q + 1]
        aop = " ".join(f"{x:02x}" for x in b[ip + 2:ip + 2 + vm.tlen(a)])
        if c == 0:
            rhs = str(struct.unpack_from("<h", b, q + 2)[0])
        else:
            rt = b[q + 2]; rhs = f"T{rt:#x}[{' '.join(f'{x:02x}' for x in b[q+3:q+3+vm.tlen(rt)])}]"
        extra = f" T{a:#x}[{aop}] {CMP.get(sel,'?'+str(sel))} {rhs}"
    elif vm is GMVM and op in (0x23, 0x24, 0x25):  # journal write: pcSel | key | value-sub
        pcsel = struct.unpack_from("<h", b, ip + 1)[0]
        key = struct.unpack_from("<H", b, ip + 3)[0]
        c = b[ip + 5]
        if c == 0:
            vs = str(struct.unpack_from("<h", b, ip + 6)[0])
        else:
            vs = f"T{b[ip+6]:#x}[{' '.join(f'{x:02x}' for x in b[ip+7:ip+7+vm.tlen(b[ip+6])])}]"
        who = "gmCtxPC" if pcsel == -1 else ("party" if pcsel == -2 else f"pc{pcsel}")
        extra = f" journal[{key:#x}] := {vs}  ({who})"
    elif op in vm.string_ops:
        w = struct.unpack_from("<H", b, ip + 1)[0]
        table = s2 if vm.string_ops[op] == 's2' else s1
        tag = "kw" if vm.string_ops[op] == 's2' else "str"
        extra = f" {tag}[{w}]"
        if table and 0 <= w < len(table): extra += f'   ; {table[w][:60]!r}'
    else:
        body = " ".join(f"{x:02x}" for x in b[ip + 1:ip + L])
        if body: extra = " " + body
    return f"  +{ip:#06x}  {nm:<11}{extra}"


def pair_strings(vm, code_dir, strs_by_dir):
    """Return (s1_dir, s2_dir) for a code block using the loader's fixed dir offsets,
    falling back to None if the target dir isn't a strings block."""
    s1 = code_dir + vm.str_off
    s2 = code_dir + vm.str2_off if vm.str2_off is not None else None
    return (s1 if s1 in strs_by_dir else None,
            s2 if (s2 is not None and s2 in strs_by_dir) else None)


# ---- container parsing ----
def parse_pak(data):
    """Returns (code blocks, strings blocks), each a list of (directory index, offset, length)."""
    first = struct.unpack_from("<I", data, 0)[0]
    recs = [(i // 8, *struct.unpack_from("<II", data, i)) for i in range(0, first, 8)]
    recs = [(i, o, l) for (i, o, l) in recs if o and l]
    def is_str(o, l):
        if l < 8: return False
        cnt = struct.unpack_from("<I", data, o)[0]
        if not (1 <= cnt < 4000) or 4 + cnt * 4 > l: return False
        prev = -1
        for k in range(cnt):
            v = struct.unpack_from("<I", data, o + 4 + k * 4)[0]
            if v < prev or v > l: return False
            prev = v
        return True
    code = [(i, o, l) for (i, o, l) in recs if not is_str(o, l)]
    strs = [(i, o, l) for (i, o, l) in recs if is_str(o, l)]
    return code, strs

def read_strings(data, o, l):
    cnt = struct.unpack_from("<I", data, o)[0]
    offs = [struct.unpack_from("<I", data, o + 4 + k * 4)[0] for k in range(cnt)]
    out = []
    for off in offs:
        try:
            end = data.index(b"\0", o + off); out.append(data[o + off:end].decode("latin-1"))
        except ValueError:
            out.append("")
    return out


PAKS = {"GMDATA": ("GMDATA.PAK", GMVM), "NPCDATA": ("NPCDATA.PAK", NPCVM)}


def classify_errors(vm, errors):
    """Split decode errors into genuine 'gaps' (an in-range opcode we can't length =
    a real structure hole) and benign 'tail' hits (op > max_op = the walker ran off the
    end of code into the block's trailing data/jump-table region)."""
    gaps = [(ip, op) for (ip, op) in errors if op <= vm.max_op]
    tail = [(ip, op) for (ip, op) in errors if op > vm.max_op]
    return gaps, tail
