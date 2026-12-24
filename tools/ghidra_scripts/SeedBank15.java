import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Program;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;

/**
 * Seeds a raw 8051 bank image with function entry points and disassembles them.
 *
 * Ghidra's raw-binary loader creates no entry point, so the default analyzer
 * run finds zero functions.  The seed list is produced independently
 * (04_analysis_scripts/bank15_seeds.py: every LCALL/ACALL/AJMP target found by
 * the in-house d51 sweep, plus the driver entry points under study).
 *
 * Arg 0: path to a text file, one hex address per line.
 */
public class SeedBank15 extends GhidraScript {
    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 1) {
            println("SEED\tERROR\tno seed file argument");
            return;
        }
        Program p = currentProgram;
        List<String> lines = Files.readAllLines(Paths.get(args[0]));
        int created = 0, skipped = 0, failed = 0;
        for (String raw : lines) {
            String line = raw.trim();
            if (line.isEmpty()) {
                continue;
            }
            try {
                Address a = p.getAddressFactory().getDefaultAddressSpace()
                        .getAddress(Long.parseLong(line, 16));
                if (a == null) {
                    failed++;
                    continue;
                }
                if (getInstructionAt(a) == null) {
                    // never start an instruction inside an existing one: that
                    // creates an overlap the decompiler cannot handle
                    if (getInstructionContaining(a) != null) {
                        skipped++;
                        continue;
                    }
                    DisassembleCommand cmd = new DisassembleCommand(a, null, true);
                    cmd.applyTo(p, monitor);
                }
                if (getFunctionAt(a) == null) {
                    createFunction(a, null);
                    created++;
                } else {
                    skipped++;
                }
            } catch (Exception e) {
                failed++;
                println("SEED\tFAIL\t" + line + "\t" + e.getMessage());
            }
        }
        println("SEEDED\t" + created + "\tskipped\t" + skipped + "\tfailed\t" + failed);
    }
}
