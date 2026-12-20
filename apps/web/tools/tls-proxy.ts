import { readFileSync, realpathSync } from "node:fs";
import http from "node:http";
import https from "node:https";
import { fileURLToPath } from "node:url";

// HTTPS in front of the web app for the tablet camera, plus a plain HTTP page that hands out the CA (deploy/pc-spbe/README.md).
const HOP = ["connection", "keep-alive", "upgrade", "proxy-connection", "transfer-encoding"];
const OK = 200;
const NOT_FOUND = 404;
const BAD_GATEWAY = 502;
const DEFAULTS = {
  dir: "/etc/spbe-gate/tls",
  target: "http://127.0.0.1:8010",
  https: "8443",
  ca: "8009",
};

type Handler = (req: http.IncomingMessage, res: http.ServerResponse) => void;

/** Forwards one request to the web app, telling it the scheme and the client address from this hop only. */
function forwarder(target: URL): Handler {
  return (req, res) => {
    const headers = { ...req.headers };
    for (const h of HOP) delete headers[h];
    headers["x-forwarded-for"] = req.socket.remoteAddress ?? "";
    headers["x-forwarded-proto"] = "https";
    const options = {
      host: target.hostname,
      port: target.port,
      method: req.method,
      path: req.url,
      headers,
    };
    const up = http.request(options, (r) => {
      res.writeHead(r.statusCode ?? BAD_GATEWAY, r.headers);
      r.pipe(res);
    });
    up.on("error", () => {
      if (!res.headersSent)
        res.writeHead(BAD_GATEWAY, { "content-type": "text/plain; charset=utf-8" });
      res.end("Aplikasi web belum menyala.");
    });
    res.on("close", () => up.destroy());
    req.pipe(up);
  };
}

/** The host name the tablet used, only when it is a plain name or address (it goes into the page). */
function hostOf(req: http.IncomingMessage): string | null {
  const name = (req.headers.host ?? "").replace(/:\d+$/, "");
  return /^[A-Za-z0-9.-]+$/.test(name) ? name : null;
}

function page(name: string | null, port: number): string {
  const app = name
    ? `<a href="https://${name}:${port}/">https://${name}:${port}/</a>`
    : `https://(alamat PC):${port}/`;
  return `<!doctype html><html lang="id"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Sertifikat SPBE Gate</title>
<body style="font-family:sans-serif;max-width:40em;margin:2em auto;padding:0 1em;line-height:1.5">
<h1>Pasang sertifikat SPBE Gate</h1>
<p>Sekali saja per tablet, supaya kamera tablet bisa dipakai untuk cek wajah.</p>
<ol>
<li><a href="/spbe-gate-ca.crt">Unduh sertifikat</a>.</li>
<li>Buka Setelan &gt; Keamanan dan privasi &gt; Setelan keamanan lainnya &gt; Pasang dari penyimpanan perangkat &gt; Sertifikat CA (Android lain: Setelan &gt; Keamanan &gt; Enkripsi &amp; kredensial &gt; Pasang sertifikat &gt; Sertifikat CA).</li>
<li>Pilih Tetap pasang, masukkan PIN layar, lalu pilih berkas spbe-gate-ca.crt dari folder Unduhan.</li>
<li>Buka aplikasi gate lewat ${app}, masuk, lalu izinkan kamera.</li>
</ol></body></html>`;
}

/** The download page on plain HTTP: the steps and the CA certificate, nothing else. */
function caPage(ca: Buffer, httpsPort: number): Handler {
  return (req, res) => {
    const path = (req.url ?? "/").split("?")[0];
    if (path === "/spbe-gate-ca.crt") {
      res.writeHead(OK, {
        "content-type": "application/x-x509-ca-cert",
        "content-disposition": 'attachment; filename="spbe-gate-ca.crt"',
      });
      res.end(ca);
    } else if (path === "/") {
      res.writeHead(OK, { "content-type": "text/html; charset=utf-8" });
      res.end(page(hostOf(req), httpsPort));
    } else {
      res.writeHead(NOT_FOUND).end();
    }
  };
}

type Options = { dir: string; target: string; httpsPort: number; caPort: number };

/** Both servers, listening; dir holds ca.crt, server.crt and server.key from deploy/pc-spbe/tls.sh. */
export function start({ dir, target, httpsPort, caPort }: Options) {
  const tls = { key: readFileSync(`${dir}/server.key`), cert: readFileSync(`${dir}/server.crt`) };
  const secure = https.createServer(tls, forwarder(new URL(target))).listen(httpsPort);
  const plain = http.createServer(caPage(readFileSync(`${dir}/ca.crt`), httpsPort)).listen(caPort);
  return { secure, plain };
}

// realpath: the service runs it through the /opt/spbe-gate/app symlink, while import.meta.url is the real path
if (process.argv[1] && realpathSync(process.argv[1]) === fileURLToPath(import.meta.url)) {
  // eslint-disable-next-line no-restricted-properties -- a standalone service of the PC SPBE, set by its systemd unit, not the app config
  const env = process.env;
  start({
    dir: env.TLS_DIR ?? DEFAULTS.dir,
    target: env.TARGET ?? DEFAULTS.target,
    httpsPort: Number(env.HTTPS_PORT ?? DEFAULTS.https),
    caPort: Number(env.CA_PORT ?? DEFAULTS.ca),
  });
}
