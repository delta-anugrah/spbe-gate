// Forwards this Mac's ports 8443 and 8009 to a PC SPBE VM so a tablet on the same Wi-Fi reaches it (test only).
import net from "node:net";

const HTTPS_PORT = 8443;
const CA_PAGE_PORT = 8009;
const PORTS = [HTTPS_PORT, CA_PAGE_PORT];
const USAGE_EXIT = 2;

const [, , vm] = process.argv;
if (vm === undefined) {
  process.stderr.write("Usage: node teruskan-port.mjs <VM address>\n");
  process.exitCode = USAGE_EXIT;
} else {
  for (const port of PORTS) {
    net
      .createServer((a) => {
        const b = net.connect(port, vm);
        a.pipe(b).pipe(a);
        a.on("error", () => b.destroy());
        b.on("error", () => a.destroy());
      })
      .listen(port, "0.0.0.0", () => process.stdout.write(`:${port} -> ${vm}:${port}\n`));
  }
}
