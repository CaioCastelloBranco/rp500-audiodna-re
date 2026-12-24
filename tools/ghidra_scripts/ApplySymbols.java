import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.Address;
import ghidra.program.model.listing.Function;
import ghidra.program.model.symbol.SourceType;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;

/**
 * Applies a keil_symbols.py table (bank, offset, name, aliases, description)
 * to the current program, for one bank.
 *
 * Arg 0: TSV path.  Arg 1: bank number.  Names are sanitised for Ghidra
 * (? -> _), the original and the C51 description go into the plate comment.
 */
public class ApplySymbols extends GhidraScript {
    private String clean(String s) {
        return s.replace('?', '_').replace('@', '_').replace('.', '_');
    }

    @Override
    public void run() throws Exception {
        String[] args = getScriptArgs();
        if (args.length < 2) {
            println("APPLY\tERROR\tusage: ApplySymbols.java <tsv> <bank>");
            return;
        }
        int bank = Integer.parseInt(args[1]);
        List<String> lines = Files.readAllLines(Paths.get(args[0]));
        int renamed = 0, created = 0, skipped = 0;
        for (String raw : lines) {
            String line = raw.trim();
            if (line.isEmpty() || line.startsWith("bank\t")) {
                continue;
            }
            String[] p = line.split("\t", -1);
            if (p.length < 4 || Integer.parseInt(p[0]) != bank) {
                continue;
            }
            Address a = toAddr(Long.parseLong(p[2], 16));
            String name = clean(p[3]);
            String note = "Keil C51 library: " + p[3]
                    + (p.length > 4 && !p[4].isEmpty() ? "  (aliases: " + p[4] + ")" : "")
                    + (p.length > 5 && !p[5].isEmpty() ? "\n" + p[5] : "");
            try {
                Function f = getFunctionAt(a);
                if (f == null) {
                    if (getInstructionAt(a) == null) {
                        if (getInstructionContaining(a) != null) {
                            skipped++;
                            continue;
                        }
                        DisassembleCommand cmd = new DisassembleCommand(a, null, true);
                        cmd.applyTo(currentProgram, monitor);
                    }
                    f = createFunction(a, name);
                    if (f == null) {
                        skipped++;
                        continue;
                    }
                    created++;
                } else {
                    f.setName(name, SourceType.USER_DEFINED);
                    renamed++;
                }
                f.setComment(note);
            } catch (Exception e) {
                skipped++;
            }
        }
        println("APPLY\trenamed\t" + renamed + "\tcreated\t" + created
                + "\tskipped\t" + skipped);
    }
}
