import ghidra.app.script.GhidraScript;
import ghidra.program.model.address.Address;
import ghidra.program.model.address.AddressRange;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.Instruction;
import ghidra.program.model.listing.Program;
import java.security.MessageDigest;

/**
 * Per-function structural audit of the current program.
 *
 *   F  entry  name  size  nranges  ninsns  first-mnemonic  last-mnemonic  body-hash
 *   R  entry  range-start  range-end
 *
 * The body hash is over the instruction bytes of every range, so it identifies
 * byte-identical routines across banks (a large fraction of the image is
 * replicated).  `nranges` > 1 means Ghidra built a non-contiguous body (a thunk
 * whose flow joins another block) - the size is then not a simple span.
 */
public class AuditFunctions extends GhidraScript {
    private static String hex(byte[] b) throws Exception {
        MessageDigest md = MessageDigest.getInstance("SHA-256");
        md.update(b);
        StringBuilder sb = new StringBuilder();
        for (byte x : md.digest()) {
            sb.append(String.format("%02x", x));
        }
        return sb.toString().substring(0, 16);
    }

    @Override
    public void run() throws Exception {
        Program p = currentProgram;
        println("PROGRAM\t" + p.getName());
        for (Function f : p.getFunctionManager().getFunctions(true)) {
            Address entry = f.getEntryPoint();
            StringBuilder ranges = new StringBuilder();
            int nr = 0;
            for (AddressRange r : f.getBody().getAddressRanges()) {
                nr++;
                ranges.append("\nR\t").append(entry).append("\t")
                      .append(r.getMinAddress()).append("\t")
                      .append(r.getMaxAddress());
            }
            Instruction first = getInstructionAt(f.getBody().getMinAddress());
            Instruction last = null;
            int n = 0;
            java.io.ByteArrayOutputStream buf = new java.io.ByteArrayOutputStream();
            for (Instruction ins : p.getListing().getInstructions(f.getBody(), true)) {
                if (first == null) {
                    first = ins;
                }
                last = ins;
                n++;
                byte[] raw = ins.getBytes();
                buf.write(raw, 0, raw.length);
            }
            String fm = first == null ? "-" : first.getMnemonicString();
            String lm = last == null ? "-" : last.getMnemonicString();
            println("F\t" + entry + "\t" + f.getName() + "\t"
                    + f.getBody().getNumAddresses() + "\t" + nr + "\t" + n + "\t"
                    + fm + "\t" + lm + "\t" + hex(buf.toByteArray()) + ranges);
        }
    }
}
