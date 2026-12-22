// Deep6MemMap.java — print the program's memory blocks (diagnostic for plan #5).
import ghidra.app.script.GhidraScript;
import ghidra.program.model.mem.MemoryBlock;

public class Deep6MemMap extends GhidraScript {
    @Override
    public void run() throws Exception {
        for (MemoryBlock b : currentProgram.getMemory().getBlocks()) {
            println(String.format("%-12s %s..%s  init=%b rwx=%b%b%b", b.getName(),
                    b.getStart(), b.getEnd(), b.isInitialized(), b.isRead(), b.isWrite(), b.isExecute()));
        }
    }
}
