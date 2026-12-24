import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.InstructionIterator;
import ghidra.program.model.listing.Program;

/**
 * Dumps every function Ghidra found in the current program as flat TSV lines:
 *
 *   F  entry  name  body-size
 *   C  entry  caller-entry  caller-name
 *   I  entry  address  mnemonic  operands
 *
 * The I lines let a host-side script rebuild the DPTR -> 0xD0xx association
 * that MOVX @DPTR hides from Ghidra's reference manager.
 */
public class DumpBank15 extends GhidraScript {
    @Override
    public void run() throws Exception {
        Program p = currentProgram;
        println("PROGRAM\t" + p.getName());
        println("LANGUAGE\t" + p.getLanguage().getLanguageID());
        FunctionManager fm = p.getFunctionManager();
        int nf = 0;
        for (Function f : fm.getFunctions(true)) {
            nf++;
            println("F\t" + f.getEntryPoint() + "\t" + f.getName() + "\t"
                    + f.getBody().getNumAddresses());
            for (Function c : f.getCallingFunctions(monitor)) {
                println("C\t" + f.getEntryPoint() + "\t" + c.getEntryPoint()
                        + "\t" + c.getName());
            }
            InstructionIterator it = p.getListing().getInstructions(f.getBody(), true);
            while (it.hasNext()) {
                Instruction ins = it.next();
                StringBuilder ops = new StringBuilder();
                for (int i = 0; i < ins.getNumOperands(); i++) {
                    if (i > 0) {
                        ops.append(", ");
                    }
                    ops.append(ins.getDefaultOperandRepresentation(i));
                }
                println("I\t" + f.getEntryPoint() + "\t" + ins.getAddress()
                        + "\t" + ins.getMnemonicString() + "\t" + ops.toString());
            }
        }
        println("COUNT\t" + nf);
    }
}
