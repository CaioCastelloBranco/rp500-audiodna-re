import ghidra.app.script.GhidraScript;
import ghidra.program.model.listing.Function;
import ghidra.program.model.listing.FunctionManager;
import ghidra.program.model.listing.Program;

public class ProbeProgram extends GhidraScript {
    @Override
    public void run() throws Exception {
        Program p = currentProgram;
        println("PROGRAM\t" + p.getName());
        println("LANGUAGE\t" + p.getLanguage().getLanguageID());
        println("FORMAT\t" + p.getExecutableFormat());
        println("IMAGEBASE\t" + p.getImageBase());
        println("MINADDR\t" + p.getMinAddress());
        println("MAXADDR\t" + p.getMaxAddress());
        FunctionManager fm = p.getFunctionManager();
        int n = 0;
        for (Function f : fm.getFunctions(true)) {
            n++;
        }
        println("FUNCTIONS\t" + n);
        for (Function f : fm.getFunctions(true)) {
            println("F\t" + f.getEntryPoint() + "\t" + f.getName() + "\t"
                    + f.getBody().getNumAddresses());
        }
    }
}
