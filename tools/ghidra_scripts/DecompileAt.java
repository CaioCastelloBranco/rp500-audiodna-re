import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;

/**
 * Decompiles the function containing each supplied address.
 *
 * usage: DecompileAt.java <addr-hex> [addr-hex ...]
 *
 * Used for A/B comparisons of language/compiler-spec changes: same addresses,
 * same data, different language definition.
 */
public class DecompileAt extends GhidraScript {
    @Override
    public void run() throws Exception {
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        for (String s : getScriptArgs()) {
            Address a = toAddr(Long.parseLong(s, 16));
            Function f = getFunctionContaining(a);
            if (f == null) {
                println("=== " + s + " : no function ===");
                continue;
            }
            DecompileResults res = dec.decompileFunction(f, 90, monitor);
            println("=== " + f.getEntryPoint() + " " + f.getName() + " ===");
            if (res.decompileCompleted()) {
                println(res.getDecompiledFunction().getC());
            } else {
                println("decompile failed: " + res.getErrorMessage());
            }
        }
        dec.dispose();
    }
}
