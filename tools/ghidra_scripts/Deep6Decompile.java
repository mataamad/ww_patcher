// Deep6Decompile.java — write one function's C pseudocode to a file.
//
//   analyzeHeadless <proj> deep6 -process deep6-hp-patch-1.00.exe -readOnly \
//       -scriptPath tools/ghidra_scripts -postScript Deep6Decompile.java <name|0xVA> <outFile>
//
// Requires the project to already carry our symbols (run Deep6Dump once). Writes clean C to
// <outFile> so the wrapper never has to scrape Ghidra's interleaved log output.

import ghidra.app.script.GhidraScript;
import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileOptions;
import ghidra.app.decompiler.DecompileResults;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.symbol.Symbol;
import ghidra.program.model.symbol.SymbolIterator;

import java.io.BufferedWriter;
import java.io.FileWriter;

public class Deep6Decompile extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) { println("Deep6Decompile: need <name|0xVA> <outFile>"); return; }
        String q = args[0].trim();
        String outFile = args[1];

        FunctionManager fm = currentProgram.getFunctionManager();
        Function f = null;
        if (q.startsWith("0x") || q.startsWith("0X")) {
            f = fm.getFunctionAt(toAddr(Long.parseLong(q.substring(2), 16)));
        } else {
            SymbolIterator si = currentProgram.getSymbolTable().getSymbols(q);
            while (si.hasNext()) {
                Symbol s = si.next();
                Function cand = fm.getFunctionAt(s.getAddress());
                if (cand != null) { f = cand; break; }
            }
        }
        String c;
        if (f == null) {
            c = "// Deep6Decompile: not found: " + q + "\n";
        } else {
            DecompInterface ifc = new DecompInterface();
            ifc.setOptions(new DecompileOptions());
            ifc.toggleCCode(true);
            ifc.openProgram(currentProgram);
            DecompileResults dr = ifc.decompileFunction(f, 60, monitor);
            c = (dr != null && dr.decompileCompleted())
                    ? dr.getDecompiledFunction().getC()
                    : "// decompile failed: " + (dr == null ? "null" : dr.getErrorMessage()) + "\n";
            ifc.dispose();
        }
        BufferedWriter w = new BufferedWriter(new FileWriter(outFile));
        w.write(c);
        w.close();
        println("Deep6Decompile: wrote " + outFile);
    }
}
