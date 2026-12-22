// Deep6Fixups.java — register-ghost signature fixes for the decomp holdouts.
//
// Invoked from Deep6Dump.java via runScript() AFTER the __deep6regcall convention is applied
// (step 2b, which resets every function to setCustomVariableStorage(false)) and BEFORE the dump loop
// (step 3), so these custom-storage overrides land in the emitted corpus and survive re-dump.
//
// Two sub-groups (see analysis/decomp-improvement-plan.md #4 for the reversing behind each):
//   genuine — the function truly reads a register the blunt __deep6regcall convention can't bind
//     (ESI/EDI params, or a register arg where the leading arg-regs are unused). Custom storage names
//     exactly the registers/stack slots it reads.
//   phantom — the leak is created by a CALLEE whose over-broad 4-register signature demanded a
//     register the caller never set. Correcting the CALLEE's storage (EAX/EDX + stack, or pure stack)
//     removes the phantom at every caller. NOTE: only callees that OVERWRITE the freed registers
//     before use are safe to narrow; callees that *preserve* them (push/pop) would then surface the
//     preserved value as in_E?X — so sprintf_ is deliberately left on the 4-reg convention.

import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.data.CharDataType;
import ghidra.program.model.data.DataType;
import ghidra.program.model.data.DoubleDataType;
import ghidra.program.model.data.IntegerDataType;
import ghidra.program.model.data.PointerDataType;
import ghidra.program.model.data.UnsignedIntegerDataType;
import ghidra.program.model.data.VoidDataType;
import ghidra.program.model.lang.Register;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.ParameterImpl;
import ghidra.program.model.listing.Variable;
import ghidra.program.model.symbol.SourceType;

import java.util.ArrayList;
import java.util.List;

public class Deep6Fixups extends GhidraScript {

    private FunctionManager fm;
    private int sigFixed = 0, sigFail = 0;

    @Override
    public void run() throws Exception {
        fm = currentProgram.getFunctionManager();

        // --- genuine: custom storage on the function itself ---
        // FUN_005abc32: XCHG memory-swap primitive — count in ECX, source/dest pointers in ESI/EDI.
        applySig(0x5abc32L, false, false, list(
            reg("count", u32(), "ECX"), reg("a", ptr(), "ESI"), reg("b", ptr(), "EDI")));
        // SB_MakeTagArea_: save-area setup — x@EDX, y@EBX, w@ECX, h on stack (EAX is scratch, set to 1).
        applySig(0x54fdd8L, false, false, list(
            reg("x", i32(), "EDX"), reg("y", i32(), "EBX"), reg("w", i32(), "ECX"), stk("h", i32(), 4)));
        // FUN_0058d6e0: virtual/callback that takes a rect pointer in EAX (reads +0x14/+0x18/+0x1c/+0x20).
        // Return set to void: the function returns nothing, and freeing the EAX return-storage lets the
        // EAX *parameter* bind (otherwise the convention's EAX-return pentry blocks a param in EAX).
        applySig(0x58d6e0L, false, true, list(reg("rect", ptr(), "EAX")));

        // --- phantom: correct the CALLEE's storage (removes the ghost at every caller) ---
        // D6_Bitmap_Draw16_ (fixes DrawTownThumb_): bitmap@EAX, canvas@EDX, then 4 stack dwords.
        applySig(0x44b660L, false, false, list(
            reg("bitmap", ptr(), "EAX"), reg("canvas", ptr(), "EDX"),
            stk("a3", i32(), 4), stk("a4", i32(), 8), stk("a5", i32(), 0xc), stk("a6", i32(), 0x10)));
        // ceil_ (fixes FUN_005a3fb8): one 8-byte double on the stack; no register args. Return set
        // to void — the function preserves EAX (push/pop), which the EAX-return convention would
        // otherwise surface as `return in_EAX`.
        applySig(0x5ac3b4L, false, true, list(stk("x", new DoubleDataType(), 4)));
        // QueueDialogMsgString_ (fixes Cmd_TogglePhaseClock_): a single message string in EAX only.
        applySig(0x589840L, false, false, list(reg("msg", ptr(new CharDataType()), "EAX")));

        // NOTE: sprintf_ (0x5ab186, Borland sprintf core) is intentionally NOT narrowed. It reads its
        // args from the stack but PRESERVES EBX/ECX/EDX (push/pop); narrowing it to stack-only surfaced
        // those preserved regs as in_E?X in its own body without fixing its one leaking caller
        // (InitSpokeTraps_ leaks via other __deep6regcall callees regardless). Left on 4-reg convention.

        println("Deep6Fixups: signatures fixed=" + sigFixed + " fail=" + sigFail);
    }

    private DataType i32() { return new IntegerDataType(); }
    private DataType u32() { return new UnsignedIntegerDataType(); }
    private DataType ptr() { return new PointerDataType(); }
    private DataType ptr(DataType to) { return new PointerDataType(to); }

    private List<Variable> list(Variable... vs) {
        List<Variable> l = new ArrayList<Variable>();
        for (Variable v : vs) l.add(v);
        return l;
    }
    private Variable reg(String name, DataType dt, String regName) throws Exception {
        Register r = currentProgram.getRegister(regName);
        return new ParameterImpl(name, dt, r, currentProgram);
    }
    private Variable stk(String name, DataType dt, int stackOffset) throws Exception {
        return new ParameterImpl(name, dt, stackOffset, currentProgram);
    }

    /** Replace a function's parameters with explicit custom storage. Uses replaceParameters (which
     *  does not touch the calling-convention name) so it also applies to functions that never took
     *  the __deep6regcall convention (e.g. FUN_0058d6e0, a vtable callback). */
    private void applySig(long va, boolean varargs, boolean retVoid, List<Variable> params) {
        Address a = toAddr(va);
        Function f = fm.getFunctionAt(a);
        if (f == null) { println("Deep6Fixups: no function at 0x" + Long.toHexString(va)); sigFail++; return; }
        try {
            // Un-flag mis-detected thunks (e.g. FUN_0058d6e0, a real 286-byte function Ghidra wrongly
            // thunked to GetDeep6CDRomRoot_): step 2b skips thunks, and the decompiler renders a thunk as its
            // target — so the custom storage below is silently ignored until the flag is cleared.
            if (f.isThunk()) f.setThunkedFunction(null);
            f.setCustomVariableStorage(true);
            f.replaceParameters(params, Function.FunctionUpdateType.CUSTOM_STORAGE, true, SourceType.USER_DEFINED);
            if (retVoid) f.setReturnType(VoidDataType.dataType, SourceType.USER_DEFINED);
            if (varargs) f.setVarArgs(true);
            sigFixed++;
        } catch (Exception e) {
            println("Deep6Fixups: sig 0x" + Long.toHexString(va) + " FAILED: "
                    + e.getClass().getSimpleName() + " " + e.getMessage());
            sigFail++;
        }
    }
}
