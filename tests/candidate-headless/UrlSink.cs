using System;
using System.IO;

// Built as a non-console entry point. No UI, browser or further process.
class UrlSink {
    static int Main(string[] args) {
        if (args.Length != 1) return 1;
        File.WriteAllText(Environment.GetEnvironmentVariable("FV_RETURN"), args[0]);
        return 0;
    }
}
