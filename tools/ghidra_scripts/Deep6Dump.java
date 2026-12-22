// Deep6Dump.java — apply our recovered symbols, then export the whole-exe corpus.
//
// Run headless as a postScript (after auto-analysis):
//   analyzeHeadless <proj> deep6 -process deep6-hp-patch-1.00.exe \
//       -scriptPath tools/ghidra_scripts \
//       -postScript Deep6Dump.java <functions.tsv> <globals.tsv> <outDir> [limit]
//
// Args:
//   functions.tsv : "VA<TAB>name"  (Borland-TDS recovered function starts; VA is hex, may be 0x-prefixed)
//   globals.tsv   : "VA<TAB>name"  (named globals from globals.h)
//   outDir        : root for disasm/, decompiled/auto/, db/*.tsv
//   limit         : optional int — dump only the first N functions (for fast iteration; 0/absent = all)
//
// Emits, under outDir:
//   disasm/<name>.asm            annotated per-function disassembly
//   decompiled/auto/<name>.c     Ghidra C pseudocode per function
//   db/functions.tsv             va, name, size, named(0/1), decompiled(0/1)
//   db/callgraph.tsv             caller_va, callee_va
//   db/global_refs.tsv           global_va, global_name, from_va, from_func_va, ref_type
//   db/collisions.tsv            name, va   (functions whose filename collided; suffixed with _<va>)
//
// Symbol application persists into the project so tools/decompile can query by name later.

import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.address.Address;
import ghidra.program.model.data.DataType;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionIterator;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Listing;
import ghidra.program.model.pcode.HighFunction;
import ghidra.program.model.pcode.HighFunctionDBUtil;
import ghidra.program.model.pcode.HighSymbol;
import ghidra.program.model.pcode.LocalSymbolMap;
import ghidra.program.model.symbol.Reference;
import ghidra.program.model.symbol.ReferenceIterator;
import ghidra.program.model.symbol.ReferenceManager;
import ghidra.program.model.symbol.SourceType;

import java.io.BufferedReader;
import java.io.BufferedWriter;
import java.io.File;
import java.io.FileReader;
import java.io.FileWriter;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class Deep6Dump extends GhidraScript {

    private long parseVa(String s) {
        s = s.trim();
        if (s.startsWith("0x") || s.startsWith("0X")) s = s.substring(2);
        return Long.parseLong(s, 16);
    }

    /** Corpus subfolder for a function: the basename of its overlay source module with dots
     *  folded to underscores ("D:\d6\work\terrain.c" -> "terrain_c", "blast.ASM" -> "blast_ASM",
     *  RTL modules like "fwrite" as-is), "__unknown" when unattributed.
     *  Keep in sync with _module_dir() in ghidra_dump.py. */
    private String moduleDir(String modPath) {
        if (modPath == null || modPath.isEmpty()) return "__unknown";
        int i = Math.max(modPath.lastIndexOf('\\'), modPath.lastIndexOf('/'));
        String base = sanitize(modPath.substring(i + 1)).replace('.', '_');
        return base.isEmpty() ? "__unknown" : base;
    }

    private String sanitize(String name) {
        StringBuilder b = new StringBuilder(name.length());
        for (int i = 0; i < name.length(); i++) {
            char c = name.charAt(i);
            if ((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9')
                    || c == '_' || c == '.' || c == '-') {
                b.append(c);
            } else {
                b.append('_');
            }
        }
        String out = b.toString();
        if (out.length() > 120) out = out.substring(0, 120);
        return out;
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 7) {
            println("Deep6Dump: need <functions.tsv> <globals.tsv> <types.h> <prototypes.tsv> <comments.tsv> <locals.tsv> <outDir> [limit]");
            return;
        }
        File functionsTsv = new File(args[0]);
        File globalsTsv = new File(args[1]);
        File typesHeader = new File(args[2]);
        File prototypesTsv = new File(args[3]);
        File commentsTsv = new File(args[4]);
        File localsTsv = new File(args[5]);
        File outDir = new File(args[6]);
        int limit = (args.length >= 8) ? Integer.parseInt(args[7].trim()) : 0;

        File disasmDir = new File(outDir, "disasm");
        File decompDir = new File(outDir, "decompiled/auto");
        File dbDir = new File(outDir, "db");
        disasmDir.mkdirs();
        decompDir.mkdirs();
        dbDir.mkdirs();

        FunctionManager fm = currentProgram.getFunctionManager();
        Listing listing = currentProgram.getListing();
        ReferenceManager refs = currentProgram.getReferenceManager();

        // ---- 1. apply function names (create the function if Ghidra missed the start) ----
        Map<Long, String> wantFuncName = new HashMap<Long, String>();
        Map<Long, String> funcModule = new HashMap<Long, String>();  // va -> source file (overlay module)
        int applied = 0, created = 0, missed = 0, disasmFirst = 0, repaired = 0, plated = 0;
        BufferedReader fr = new BufferedReader(new FileReader(functionsTsv));
        String line;
        while ((line = fr.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] p = line.split("\t");
            if (p.length < 2) continue;
            long va = parseVa(p[0]);
            String name = p[1].trim();
            String module = (p.length >= 3) ? p[2].trim() : "";
            wantFuncName.put(Long.valueOf(va), name);
            if (!module.isEmpty()) funcModule.put(Long.valueOf(va), module);
            Address a = toAddr(va);
            Function f = fm.getFunctionAt(a);
            if (f == null) {
                // Clean-import safety: auto-analysis only disassembles code reachable via direct
                // references, so symbol-table-only entries (reached via vtables / computed calls) are
                // left as raw bytes. createFunction on undisassembled bytes yields a 1-byte-body stub
                // — the decompiler still works (it lifts pcode from the raw bytes) but the .asm dump,
                // which walks getBody(), comes out EMPTY. Disassemble the entry first so the flow
                // trace covers the whole function. This is what makes the corpus reproducible from a
                // clean --reimport (previously it silently depended on accumulated project state).
                if (getInstructionAt(a) == null) { disassemble(a); disasmFirst++; }
                try {
                    f = createFunction(a, name);
                    if (f != null) created++;
                } catch (Exception e) {
                    f = null;
                }
            }
            if (f == null) { missed++; continue; }
            // Repair an already-collapsed body (a 1-byte stub persisted in the project from an earlier
            // run that created it before disassembly): recompute the body by re-tracing flow from the
            // entry (recreateFunction=true). Belt-and-suspenders for -process (non-reimport) runs.
            if (f.getBody().getNumAddresses() <= 1) {
                if (getInstructionAt(a) == null) disassemble(a);
                try {
                    new ghidra.app.cmd.function.CreateFunctionCmd(
                        name, a, null, SourceType.USER_DEFINED, false, true).applyTo(currentProgram, monitor);
                    f = fm.getFunctionAt(a);
                    if (f != null) repaired++;
                } catch (Exception e) { /* leave the stub; better than crashing the whole dump */ }
                if (f == null) { missed++; continue; }
            }
            try {
                if (!name.equals(f.getName())) f.setName(name, SourceType.USER_DEFINED);
                applied++;
            } catch (Exception e) {
                // duplicate-name-in-namespace etc.; leave as-is
            }
            // source-file attribution (#10 module map) as the plate comment — shows as the /* */
            // header in the decomp and above the entry in the listing. Overwritten each run;
            // when comments.tsv lands (#3) its notes should append below this line.
            if (!module.isEmpty()) {
                try {
                    listing.setComment(a, ghidra.program.model.listing.CodeUnit.PLATE_COMMENT,
                            "src: " + module);
                    plated++;
                } catch (Exception e) { /* comment is best-effort */ }
            }
        }
        fr.close();
        println("Deep6Dump: functions — applied=" + applied + " created=" + created + " missed=" + missed
                + " disasmFirst=" + disasmFirst + " repaired=" + repaired + " srcPlated=" + plated);

        // ---- 1b. analyze the code we just disassembled ----
        // disassemble() above only follows direct flow, so functions with computed/switch jumps get
        // just their first basic blocks (body has internal gaps — the .asm misses the case code even
        // though the decompiler recovers it). Run the analyzers over the newly-changed set so the
        // Decompiler Switch Analysis resolves the jump tables and extends each body to its full span.
        if (disasmFirst > 0 || repaired > 0) {
            try {
                analyzeChanges(currentProgram);
                println("Deep6Dump: analyzeChanges completed (fills switch-jump body gaps)");
            } catch (Exception e) {
                println("Deep6Dump: analyzeChanges FAILED: " + e.getMessage());
            }
        }

        // ---- 2. parse our curated types header into the program's DataTypeManager ----
        ghidra.program.model.data.DataTypeManager dtm = currentProgram.getDataTypeManager();
        if (typesHeader.exists()) {
            // idempotent: drop our previously-parsed structs AND enums first (else -process re-runs
            // make .conflict dups, which resolveType then can't find by the clean name)
            String htext = new String(java.nio.file.Files.readAllBytes(typesHeader.toPath()));
            java.util.regex.Matcher mm =
                java.util.regex.Pattern.compile("(?:struct|enum)\\s+(\\w+)").matcher(htext);
            while (mm.find()) {
                ghidra.program.model.data.DataType ex = dtm.getDataType("/" + mm.group(1));
                if (ex != null) try { dtm.remove(ex, monitor); } catch (Exception e) { }
            }
            try (java.io.InputStream is = new java.io.FileInputStream(typesHeader)) {
                new ghidra.app.util.cparser.C.CParser(dtm, true, new ghidra.program.model.data.DataTypeManager[0]).parse(is);
                println("Deep6Dump: parsed types header " + typesHeader.getName());
            } catch (Exception e) {
                println("Deep6Dump: types header parse FAILED: " + e.getMessage());
            }
        }

        // ---- 2a-pre. map the FULL .bss virtual region (decomp plan #5) ----
        // Borland emits .bss with VirtualSize=0, and Ghidra's PE loader mis-sizes the block: it
        // creates .bss at 0x600000 but clamps its length to the FILE size (0x232893), so the block
        // ends at 0x832892 while the section's real span is rva 0x200000 + SizeOfRawData 0x778e00 =
        // 0x600000..0xD78DFF (next mapped section .idata starts at 0xD80000). Globals above the
        // clamp (0x903c2c.._gInputKeys) threw CodeUnitInsertionException on typing ("name-only"
        // below). Fill every unmapped gap in the real span with an uninitialized RW block.
        ghidra.program.model.mem.Memory mem = currentProgram.getMemory();
        long bssLo = 0x600000L, bssHi = 0xD78E00L;  // [lo, hi)
        long cursor = bssLo;
        int bssMade = 0;
        java.util.List<ghidra.program.model.mem.MemoryBlock> blocks =
                new java.util.ArrayList<ghidra.program.model.mem.MemoryBlock>();
        for (ghidra.program.model.mem.MemoryBlock b : mem.getBlocks()) blocks.add(b);
        for (ghidra.program.model.mem.MemoryBlock b : blocks) {
            long bs = b.getStart().getOffset(), be = b.getEnd().getOffset() + 1;
            if (be <= cursor || bs >= bssHi) continue;
            if (bs > cursor) bssMade += makeBssGap(mem, cursor, bs);
            cursor = Math.max(cursor, be);
        }
        if (cursor < bssHi) bssMade += makeBssGap(mem, cursor, bssHi);
        if (bssMade > 0) println("Deep6Dump: .bss — filled " + bssMade + " unmapped gap(s) up to 0xd78e00");

        // ---- 2a. apply global labels + types ----
        Map<Long, String> globalName = new HashMap<Long, String>();
        int glabels = 0, gtyped = 0, gtypeFail = 0, gUnmapped = 0;
        BufferedReader gr = new BufferedReader(new FileReader(globalsTsv));
        while ((line = gr.readLine()) != null) {
            line = line.trim();
            if (line.isEmpty() || line.startsWith("#")) continue;
            String[] p = line.split("\t");
            if (p.length < 2) continue;
            long va = parseVa(p[0]);
            String name = p[1].trim();
            String typeExpr = (p.length >= 3) ? p[2].trim() : "";
            globalName.put(Long.valueOf(va), name);
            try {
                createLabel(toAddr(va), name, true, SourceType.USER_DEFINED);
                glabels++;
            } catch (Exception e) {
                // out-of-range / already-there
            }
            if (!typeExpr.isEmpty()) {
                DataType dt = resolveType(typeExpr, dtm);
                if (dt == null) {
                    gtypeFail++;
                    println("  gtypeFail " + name + " (" + typeExpr + "): unresolved");
                } else {
                    try {
                        Address a = toAddr(va);
                        clearListing(a, a.add(dt.getLength() - 1));
                        createData(a, dt);
                        gtyped++;
                    } catch (ghidra.program.model.util.CodeUnitInsertionException ie) {
                        // Expected for globals in the unmapped .bss virtual region (Borland VirtualSize=0):
                        // the label still applies, so it renders by name — we just can't set a type. See
                        // analysis/decomp-improvement-plan.md (#1). Count separately, don't spam.
                        gUnmapped++;
                    } catch (Exception e) {
                        gtypeFail++;
                        println("  gtypeFail " + name + " (" + typeExpr + "): " + e.getClass().getSimpleName()
                                + " " + e.getMessage());
                    }
                }
            }
        }
        gr.close();
        println("Deep6Dump: globals — labels=" + glabels + " typed=" + gtyped
                + " unmapped-bss(name-only)=" + gUnmapped + " typeFail=" + gtypeFail);

        // ---- 2b. install + apply the engine's eax/edx/ebx/ecx register convention ----
        // W&W passes integer/pointer args in EAX,EDX,EBX,ECX (empirically eax>edx>ebx>ecx usage;
        // ebx>ecx proves ebx is arg #3), then the stack; returns in EAX (EDX:EAX for 64-bit).
        // No stock Ghidra convention matches (borland __fastcall is only eax,edx,ecx), so we install
        // a spec extension and tag every function with it — this recovers register args the default
        // __cdecl/windows import left as in_EAX/unaff_EBX. extrapop="unknown" lets each fn's `ret N`
        // decide stack cleanup (the codebase mixes caller/callee cleanup).
        String convXml =
            "<prototype name=\"__deep6regcall\" extrapop=\"unknown\" stackshift=\"4\">\n" +
            "  <input>\n" +
            "    <pentry minsize=\"1\" maxsize=\"4\"><register name=\"EAX\"/></pentry>\n" +
            "    <pentry minsize=\"1\" maxsize=\"4\"><register name=\"EDX\"/></pentry>\n" +
            "    <pentry minsize=\"1\" maxsize=\"4\"><register name=\"EBX\"/></pentry>\n" +
            "    <pentry minsize=\"1\" maxsize=\"4\"><register name=\"ECX\"/></pentry>\n" +
            "    <pentry minsize=\"1\" maxsize=\"500\" align=\"4\"><addr offset=\"4\" space=\"stack\"/></pentry>\n" +
            "  </input>\n" +
            "  <output>\n" +
            "    <pentry minsize=\"1\" maxsize=\"4\"><register name=\"EAX\"/></pentry>\n" +
            "    <pentry minsize=\"5\" maxsize=\"8\"><addr space=\"join\" piece1=\"EDX\" piece2=\"EAX\"/></pentry>\n" +
            "  </output>\n" +
            "  <unaffected>\n" +
            "    <register name=\"ESP\"/><register name=\"EBP\"/><register name=\"ESI\"/><register name=\"EDI\"/>\n" +
            "  </unaffected>\n" +
            "  <killedbycall>\n" +
            "    <register name=\"EAX\"/><register name=\"EDX\"/><register name=\"EBX\"/><register name=\"ECX\"/>\n" +
            "  </killedbycall>\n" +
            "</prototype>\n";
        boolean convOk = false;
        int txid = currentProgram.startTransaction("deep6 register convention");
        try {
            ghidra.program.database.SpecExtension ext =
                new ghidra.program.database.SpecExtension(currentProgram);
            ext.addReplaceCompilerSpecExtension(convXml, monitor);
            convOk = true;
        } catch (Exception e) {
            println("Deep6Dump: convention extension FAILED: " + e.getMessage());
        } finally {
            currentProgram.endTransaction(txid, true);
        }
        int convSet = 0, convFail = 0;
        if (convOk) {
            FunctionIterator cit = fm.getFunctions(true);
            while (cit.hasNext()) {
                Function cf = cit.next();
                if (cf.isExternal() || cf.isThunk()) continue; // leave imports/thunks on their real convention
                try {
                    cf.setCallingConvention("__deep6regcall");
                    cf.setCustomVariableStorage(false);
                    convSet++;
                } catch (Exception e) {
                    convFail++;
                }
            }
        }
        println("Deep6Dump: convention __deep6regcall — installed=" + convOk
                + " applied=" + convSet + " fail=" + convFail);

        // ---- 2c. targeted holdout cleanups ----
        // (a) Ghidra auto-analysis creates a garbage "function" at 0x5b1dc1 over a Borland runtime
        // DATA table (its decomp ends in halt_baddata). Remove it + clear the code so it is dumped as
        // data, not a function. Done INLINE (not via runScript) because a function removal must run in
        // this script's own transaction to be visible to the dump below. (The other two data-as-code
        // addresses are DirectX globals excluded from functions.tsv upstream.)
        try {
            Address dva = toAddr(0x5b1dc1L);
            Function df = fm.getFunctionAt(dva);
            if (df != null) {
                long dlen = df.getBody().getNumAddresses();
                fm.removeFunction(dva);
                try { clearListing(dva, dva.add(dlen - 1)); } catch (Exception e2) { /* leave cleared */ }
                println("Deep6Dump: removed data-as-code function at 0x5b1dc1 (len=" + dlen + ")");
            }
        } catch (Exception e) {
            println("Deep6Dump: 0x5b1dc1 removal FAILED: " + e.getMessage());
        }
        // (b) register-ghost signature fixes live in the companion Deep6Fixups.java (custom storage +
        // callee-signature corrections). Kept in a separate file to keep this file's diff minimal.
        try {
            runScript("Deep6Fixups.java");
        } catch (Exception e) {
            println("Deep6Dump: Deep6Fixups FAILED: " + e.getMessage());
        }

        // ---- 2d. apply curated function prototypes (decomp plan #2) ----
        // Named+typed params for functions whose register/stack mapping is confirmed. Storage is left
        // DYNAMIC so the __deep6regcall convention assigns EAX,EDX,EBX,ECX,stack in column order; only
        // the names + data types come from the TSV, and they propagate to every call site.
        int protoOk = 0, protoMiss = 0, protoFail = 0;
        if (prototypesTsv.exists()) {
            BufferedReader pr = new BufferedReader(new FileReader(prototypesTsv));
            String pline;
            while ((pline = pr.readLine()) != null) {
                String s = pline.trim();
                if (s.isEmpty() || s.startsWith("#")) continue;
                String[] cols = pline.split("\t");
                // tolerate multiple tabs / spaced columns: drop empty splits
                java.util.List<String> parts = new ArrayList<String>();
                for (String c : cols) if (!c.trim().isEmpty()) parts.add(c.trim());
                if (parts.size() < 2) continue;
                String fname = parts.get(0);
                String retExpr = parts.get(1);
                String paramList = (parts.size() >= 3) ? parts.get(2) : "";

                java.util.List<Function> matches = getGlobalFunctions(fname);
                if (matches == null || matches.isEmpty()) { protoMiss++; continue; }
                Function f = matches.get(0);
                try {
                    DataType ret = resolveType(retExpr, dtm);
                    if (ret == null) { protoFail++; println("  protoFail " + fname + ": bad return '" + retExpr + "'"); continue; }
                    java.util.List<ghidra.program.model.listing.Variable> params =
                        new ArrayList<ghidra.program.model.listing.Variable>();
                    boolean bad = false;
                    if (!paramList.isEmpty() && !paramList.equalsIgnoreCase("(void)") && !paramList.equalsIgnoreCase("void")) {
                        for (String p : paramList.split(",")) {
                            p = p.trim();
                            if (p.isEmpty()) continue;
                            int sp = p.lastIndexOf(' ');       // rightmost token = name, rest = type
                            int st = p.lastIndexOf('*');
                            int cut = Math.max(sp, st) + 1;    // handle "char *str" (no space) too
                            String pname = p.substring(cut).trim();
                            String ptype = p.substring(0, cut).trim();
                            DataType dt = resolveType(ptype, dtm);
                            if (dt == null || pname.isEmpty()) { bad = true; println("  protoFail " + fname + ": bad param '" + p + "'"); break; }
                            params.add(new ghidra.program.model.listing.ParameterImpl(pname, dt, currentProgram));
                        }
                    }
                    if (bad) { protoFail++; continue; }
                    f.setCustomVariableStorage(false);
                    f.setReturnType(ret, SourceType.USER_DEFINED);
                    f.replaceParameters(params,
                        Function.FunctionUpdateType.DYNAMIC_STORAGE_FORMAL_PARAMS, true, SourceType.USER_DEFINED);
                    protoOk++;
                } catch (Exception e) {
                    protoFail++;
                    println("  protoFail " + fname + ": " + e.getClass().getSimpleName() + " " + e.getMessage());
                }
            }
            pr.close();
        }
        println("Deep6Dump: prototypes — applied=" + protoOk + " notFound=" + protoMiss + " fail=" + protoFail);

        // ---- 2e. curated "why" notes as comments (decomp plan #3) ----
        // A function-entry note APPENDS to the plate comment (which already holds "src: <module>"),
        // so it renders as the decomp's /* */ header; a non-entry VA gets a PRE comment. noteByVa also
        // feeds the .asm header dump below so the note shows in both surfaces.
        Map<Long, String> noteByVa = new HashMap<Long, String>();
        int noteOk = 0, noteMiss = 0;
        if (commentsTsv.exists()) {
            BufferedReader cr = new BufferedReader(new FileReader(commentsTsv));
            String cliteral;
            while ((cliteral = cr.readLine()) != null) {
                if (cliteral.trim().isEmpty() || cliteral.trim().startsWith("#")) continue;
                int tab = cliteral.indexOf('\t');
                if (tab < 0) continue;
                String target = cliteral.substring(0, tab).trim();
                String note = cliteral.substring(tab + 1).trim();
                if (target.isEmpty() || note.isEmpty()) continue;

                long va;
                boolean isEntry;
                if (target.startsWith("0x") || target.startsWith("0X")) {
                    va = parseVa(target);
                    isEntry = fm.getFunctionAt(toAddr(va)) != null;
                } else {
                    java.util.List<Function> ms = getGlobalFunctions(target);
                    if (ms == null || ms.isEmpty()) { noteMiss++; continue; }
                    va = ms.get(0).getEntryPoint().getOffset();
                    isEntry = true;
                }
                Address ca = toAddr(va);
                try {
                    if (isEntry) {
                        noteByVa.put(Long.valueOf(va), note);
                        String plate = listing.getComment(ghidra.program.model.listing.CodeUnit.PLATE_COMMENT, ca);
                        String merged = (plate == null || plate.isEmpty()) ? note : plate + "\n" + note;
                        listing.setComment(ca, ghidra.program.model.listing.CodeUnit.PLATE_COMMENT, merged);
                    } else {
                        listing.setComment(ca, ghidra.program.model.listing.CodeUnit.PRE_COMMENT, note);
                    }
                    noteOk++;
                } catch (Exception e) { noteMiss++; }
            }
            cr.close();
        }
        println("Deep6Dump: comments — applied=" + noteOk + " notFound/fail=" + noteMiss);

        // ---- 2f. curated local-variable names (decomp plan #9) ----
        // Rename decompiler locals per locals.tsv (func<TAB>ghidra-autoname<TAB>newname). Keyed by the
        // Ghidra auto-name: STACK locals (local_XX) encode their stack offset so the key is stable
        // across runs; register temporaries (iVarN/uVarN) are less stable — seed stack locals. Committed
        // via HighFunctionDBUtil so the dump's own decompile (step 3) picks the names up.
        int locOk = 0, locMiss = 0;
        if (localsTsv.exists()) {
            // group targets by function name: fname -> (autoname -> newname)
            Map<String, Map<String, String>> byFunc = new HashMap<String, Map<String, String>>();
            BufferedReader lr = new BufferedReader(new FileReader(localsTsv));
            String lline;
            while ((lline = lr.readLine()) != null) {
                if (lline.trim().isEmpty() || lline.trim().startsWith("#")) continue;
                String[] c = lline.split("\t");
                java.util.List<String> pp = new ArrayList<String>();
                for (String x : c) if (!x.trim().isEmpty()) pp.add(x.trim());
                if (pp.size() < 3) continue;
                Map<String, String> m = byFunc.get(pp.get(0));
                if (m == null) { m = new HashMap<String, String>(); byFunc.put(pp.get(0), m); }
                m.put(pp.get(1), pp.get(2));
            }
            lr.close();

            DecompInterface lifc = new DecompInterface();
            lifc.setOptions(new DecompileOptions());
            lifc.toggleCCode(true);
            lifc.openProgram(currentProgram);
            for (Map.Entry<String, Map<String, String>> fe : byFunc.entrySet()) {
                java.util.List<Function> ms = getGlobalFunctions(fe.getKey());
                if (ms == null || ms.isEmpty()) { locMiss += fe.getValue().size(); continue; }
                try {
                    DecompileResults dr = lifc.decompileFunction(ms.get(0), 60, monitor);
                    if (dr == null || !dr.decompileCompleted()) { locMiss += fe.getValue().size(); continue; }
                    LocalSymbolMap lsm = dr.getHighFunction().getLocalSymbolMap();
                    Map<String, HighSymbol> byName = new HashMap<String, HighSymbol>();
                    java.util.Iterator<HighSymbol> sit = lsm.getSymbols();
                    while (sit.hasNext()) { HighSymbol hs = sit.next(); byName.put(hs.getName(), hs); }
                    for (Map.Entry<String, String> ren : fe.getValue().entrySet()) {
                        HighSymbol hs = byName.get(ren.getKey());
                        if (hs == null) { locMiss++; println("  locMiss " + fe.getKey() + ": no local '" + ren.getKey() + "'"); continue; }
                        try {
                            HighFunctionDBUtil.updateDBVariable(hs, ren.getValue(), null, SourceType.USER_DEFINED);
                            locOk++;
                        } catch (Exception e) { locMiss++; println("  locFail " + fe.getKey() + "." + ren.getKey() + ": " + e.getMessage()); }
                    }
                } catch (Exception e) { locMiss += fe.getValue().size(); }
            }
            lifc.dispose();
        }
        println("Deep6Dump: locals — applied=" + locOk + " notFound/fail=" + locMiss);

        // ---- 3. dump per-function asm + C, and collect DB rows ----
        DecompInterface ifc = new DecompInterface();
        DecompileOptions opts = new DecompileOptions();
        ifc.setOptions(opts);
        ifc.toggleCCode(true);
        ifc.openProgram(currentProgram);

        BufferedWriter funcCsv = new BufferedWriter(new FileWriter(new File(dbDir, "functions.tsv")));
        BufferedWriter callCsv = new BufferedWriter(new FileWriter(new File(dbDir, "callgraph.tsv")));
        BufferedWriter collCsv = new BufferedWriter(new FileWriter(new File(dbDir, "collisions.tsv")));
        funcCsv.write("va\tname\tsize\tnamed\tdecompiled\tmodule\n");
        callCsv.write("caller_va\tcallee_va\n");
        collCsv.write("name\tva\n");

        Set<String> usedNames = new HashSet<String>();
        FunctionIterator it = fm.getFunctions(true);
        int total = fm.getFunctionCount();
        int idx = 0, decompOk = 0, decompFail = 0;
        while (it.hasNext()) {
            if (monitor.isCancelled()) break;
            Function f = it.next();
            idx++;
            if (limit > 0 && idx > limit) break;
            long va = f.getEntryPoint().getOffset();
            String rawName = f.getName();
            boolean named = wantFuncName.containsKey(Long.valueOf(va));

            String base = sanitize(rawName);
            String fileBase = base;
            if (usedNames.contains(fileBase)) {
                fileBase = base + "_" + Long.toHexString(va);
                collCsv.write(rawName + "\t0x" + Long.toHexString(va) + "\n");
            }
            usedNames.add(fileBase);

            // --- disasm ---
            StringBuilder asm = new StringBuilder();
            asm.append("; ").append(rawName).append("  entry=0x").append(Long.toHexString(va))
               .append("  size=").append(f.getBody().getNumAddresses()).append("\n");
            String srcModule = funcModule.get(Long.valueOf(va));
            if (srcModule != null) asm.append("; src: ").append(srcModule).append("\n");
            String noteHere = noteByVa.get(Long.valueOf(va));
            if (noteHere != null) asm.append("; note: ").append(noteHere).append("\n");
            asm.append("; ---------------------------------------------------------------\n");
            // corpus files are grouped one folder per source module (decomp plan: #10 layout)
            String mdir = moduleDir(srcModule);
            File asmOut = new File(disasmDir, mdir);
            File decompOut = new File(decompDir, mdir);
            asmOut.mkdirs();
            decompOut.mkdirs();
            InstructionIterator ii = listing.getInstructions(f.getBody(), true);
            while (ii.hasNext()) {
                Instruction ins = ii.next();
                byte[] bytes = ins.getBytes();
                StringBuilder hx = new StringBuilder();
                for (int k = 0; k < bytes.length; k++) hx.append(String.format("%02x", bytes[k] & 0xff));
                asm.append(String.format("%08x  %-16s  %s%n",
                        ins.getAddress().getOffset(), hx.toString(), ins.toString()));
            }
            writeFile(new File(asmOut, fileBase + ".asm"), asm.toString());

            // --- decomp ---
            boolean ok = false;
            String c;
            try {
                DecompileResults dr = ifc.decompileFunction(f, 60, monitor);
                if (dr != null && dr.decompileCompleted()) {
                    c = dr.getDecompiledFunction().getC();
                    ok = true;
                } else {
                    c = "// decompile failed: " + (dr == null ? "null" : dr.getErrorMessage()) + "\n";
                }
            } catch (Exception e) {
                c = "// decompile exception: " + e.getMessage() + "\n";
            }
            if (ok) decompOk++; else decompFail++;
            writeFile(new File(decompOut, fileBase + ".c"), c);

            funcCsv.write("0x" + Long.toHexString(va) + "\t" + rawName + "\t"
                    + f.getBody().getNumAddresses() + "\t" + (named ? 1 : 0) + "\t" + (ok ? 1 : 0)
                    + "\t" + (srcModule == null ? "" : srcModule) + "\n");

            // --- callgraph ---
            try {
                Set<Function> callees = f.getCalledFunctions(monitor);
                for (Function cal : callees) {
                    callCsv.write("0x" + Long.toHexString(va) + "\t0x"
                            + Long.toHexString(cal.getEntryPoint().getOffset()) + "\n");
                }
            } catch (Exception e) { /* ignore */ }

            if (idx % 500 == 0) println("Deep6Dump: " + idx + "/" + total + " functions...");
        }
        funcCsv.close();
        callCsv.close();
        collCsv.close();

        // ---- 4. references TO each named global ----
        BufferedWriter grefCsv = new BufferedWriter(new FileWriter(new File(dbDir, "global_refs.tsv")));
        grefCsv.write("global_va\tglobal_name\tfrom_va\tfrom_func_va\tref_type\n");
        for (Map.Entry<Long, String> e : globalName.entrySet()) {
            Address ga = toAddr(e.getKey().longValue());
            ReferenceIterator ri = refs.getReferencesTo(ga);
            while (ri.hasNext()) {
                Reference r = ri.next();
                Address from = r.getFromAddress();
                Function ff = fm.getFunctionContaining(from);
                String ffva = (ff == null) ? "" : ("0x" + Long.toHexString(ff.getEntryPoint().getOffset()));
                grefCsv.write("0x" + Long.toHexString(e.getKey().longValue()) + "\t" + e.getValue()
                        + "\t0x" + Long.toHexString(from.getOffset()) + "\t" + ffva
                        + "\t" + r.getReferenceType().getName() + "\n");
            }
        }
        grefCsv.close();

        ifc.dispose();
        println("Deep6Dump: DONE — dumped " + idx + " funcs, decompOk=" + decompOk + " decompFail=" + decompFail);
    }

    /** Create one uninitialized RW block over [lo, hi); returns 1 on success, 0 on failure. */
    private int makeBssGap(ghidra.program.model.mem.Memory mem, long lo, long hi) {
        try {
            ghidra.program.model.mem.MemoryBlock mb = mem.createUninitializedBlock(
                    ".bss_gap_" + Long.toHexString(lo), toAddr(lo), hi - lo, false);
            mb.setRead(true);
            mb.setWrite(true);
            mb.setExecute(false);
            println("Deep6Dump: .bss gap mapped 0x" + Long.toHexString(lo) + "..0x" + Long.toHexString(hi - 1));
            return 1;
        } catch (Exception e) {
            println("Deep6Dump: .bss gap 0x" + Long.toHexString(lo) + " FAILED: " + e.getMessage());
            return 0;
        }
    }

    private void writeFile(File f, String content) throws Exception {
        BufferedWriter w = new BufferedWriter(new FileWriter(f));
        w.write(content);
        w.close();
    }

    /** Resolve a small type expression: "int", "byte", "void *", "PcRecord[8]", "char *[256]".
     *  Suffix order handled: strip trailing [N] (array), then trailing *'s (pointer), resolve base
     *  from Ghidra builtins or the DataTypeManager (structs parsed from the header). */
    private DataType resolveType(String expr, ghidra.program.model.data.DataTypeManager dtm) {
        expr = expr.trim();
        int arr = -1;
        int lb = expr.indexOf('[');
        if (lb >= 0) {
            int rb = expr.indexOf(']', lb);
            if (rb < 0) return null;
            try { arr = Integer.parseInt(expr.substring(lb + 1, rb).trim()); } catch (Exception e) { return null; }
            expr = expr.substring(0, lb).trim();
        }
        int ptr = 0;
        while (expr.endsWith("*")) { ptr++; expr = expr.substring(0, expr.length() - 1).trim(); }
        DataType base = builtin(expr);
        if (base == null) base = dtm.getDataType("/" + expr);
        if (base == null) return null;
        for (int i = 0; i < ptr; i++) base = new ghidra.program.model.data.PointerDataType(base);
        if (arr >= 0) base = new ghidra.program.model.data.ArrayDataType(base, arr, base.getLength());
        return base;
    }

    private DataType builtin(String n) {
        if (n.equals("int"))    return new ghidra.program.model.data.IntegerDataType();
        if (n.equals("uint"))   return new ghidra.program.model.data.UnsignedIntegerDataType();
        if (n.equals("short"))  return new ghidra.program.model.data.ShortDataType();
        if (n.equals("ushort")) return new ghidra.program.model.data.UnsignedShortDataType();
        if (n.equals("char"))   return new ghidra.program.model.data.CharDataType();
        if (n.equals("byte") || n.equals("uchar")) return new ghidra.program.model.data.ByteDataType();
        if (n.equals("void"))   return new ghidra.program.model.data.VoidDataType();
        return null;
    }
}
