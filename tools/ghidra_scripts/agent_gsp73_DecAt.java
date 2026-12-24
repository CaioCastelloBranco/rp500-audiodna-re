import ghidra.app.decompiler.DecompInterface;
import ghidra.app.decompiler.DecompileResults;
import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;

/**
 * agent_gsp73: disassemble + create a function at each given address, then
 * decompile it.  Works even when the stock analyzer never seeded the routine.
 *
 * usage: DecAt.java <addr-hex> [addr-hex ...]
 */
public class agent_gsp73_DecAt extends GhidraScript {
    @Override
    public void run() throws Exception {
        DecompInterface dec = new DecompInterface();
        dec.openProgram(currentProgram);
        for (String s : getScriptArgs()) {
            Address a = toAddr(Long.parseLong(s, 16));
            Function f = getFunctionContaining(a);
            if (f == null) {
                disassemble(a);
                f = createFunction(a, null);
                if (f == null) {
                    println("=== " + s + " : could not create function ===");
                    continue;
                }
                // give the decompiler a body: follow until return/transfer
                Instruction ins = getInstructionAt(a);
                int n = 0;
                while (ins != null && n < 400) {
                    if (ins.getMnemonicString().startsWith("RET")) break;
                    ins = getInstructionAfter(ins);
                    n++;
                }
                if (ins != null) {
                    createFunction(ins.getAddress(), null);
                }
            }
            DecompileResults res = dec.decompileFunction(f, 120, monitor);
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
