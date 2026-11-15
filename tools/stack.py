"""Run the dev stack (make dev: web app + edge processing service + local Postgres) in the
background, for make up / down / status / logs / reset. Standard library only, so it runs on the
Mac and the Windows dev laptop alike.

    python tools/stack.py up --web-port 8010 --edge-port 8011 --make make --edge-python PY
        [--target prod]                              next build + next start instead of next dev
    python tools/stack.py down --edge-python PY       stop web + edge, then the local Postgres
    python tools/stack.py status --web-port 8010 --edge-port 8011
    python tools/stack.py logs                        follow .devdata/dev.log (Ctrl+C: stop)
    python tools/stack.py reset --edge-python PY      down, then delete .devdata/ (asks first)
"""

import argparse
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / ".devdata"
PID = DATA / "dev.pid"
LOG = DATA / "dev.log"
WINDOWS = os.name == "nt"
# The first next dev compile (or next build for prod) and the edge's model loading take a while.
READY_TIMEOUT_S = 480


def alive(pid: int) -> bool:
    if WINDOWS:  # os.kill on Windows terminates the process instead of probing it
        out = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True
        ).stdout
        return str(pid) in out
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def running_pid() -> int | None:
    if not PID.exists():
        return None
    pid = int(PID.read_text().strip() or 0)
    if pid and alive(pid):
        return pid
    PID.unlink()
    return None


def answers(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3):
            return True
    except urllib.error.HTTPError:
        return True  # any HTTP answer means the server is up
    except (urllib.error.URLError, OSError):
        return False


def web_url(port: int) -> str:
    return f"http://localhost:{port}/"  # not 127.0.0.1: next dev blocks its dev resources there


def edge_url(port: int) -> str:
    return f"http://127.0.0.1:{port}/api/health"


def postgres_running() -> bool:
    return (DATA / "pg" / "postmaster.pid").exists()


def tail(lines: int = 30) -> str:
    if not LOG.exists():
        return ""
    return "\n".join(LOG.read_text(errors="replace").splitlines()[-lines:])


def up(args: argparse.Namespace) -> int:
    if pid := running_pid():
        print(f"Sudah jalan (pid {pid}): {web_url(args.web_port)}  (make status, make down)")
        return 0
    DATA.mkdir(exist_ok=True)
    cmd = [
        args.make,
        "--no-print-directory",
        args.target,
        f"WEB_PORT={args.web_port}",
        f"EDGE_PROCESS_PORT={args.edge_port}",
    ]
    with LOG.open("w") as log:
        if sys.platform == "win32":  # spelled out so mypy knows the Windows-only flag
            flags = subprocess.CREATE_NEW_PROCESS_GROUP
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=log, creationflags=flags)
        else:
            proc = subprocess.Popen(cmd, cwd=ROOT, stdout=log, stderr=log, start_new_session=True)
    PID.write_text(str(proc.pid))
    print(f"Menyalakan web + edge + Postgres lokal (log: {LOG.relative_to(ROOT)}) ...")
    deadline = time.monotonic() + READY_TIMEOUT_S
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            PID.unlink(missing_ok=True)
            print(f"Gagal menyala (kode {proc.returncode}). Akhir log:\n{tail()}", file=sys.stderr)
            return 1
        if answers(web_url(args.web_port)) and answers(edge_url(args.edge_port)):
            print(f"Siap: {web_url(args.web_port)}  (make logs, make down)")
            return 0
        time.sleep(2)
    print(f"Belum menjawab setelah {READY_TIMEOUT_S} detik; cek make logs.", file=sys.stderr)
    return 1


def stop_group(pid: int) -> None:
    if WINDOWS:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
        return
    os.killpg(pid, signal.SIGTERM)
    for _ in range(20):
        if not alive(pid):
            return
        time.sleep(0.5)
    os.killpg(pid, signal.SIGKILL)


def down(args: argparse.Namespace) -> int:
    if pid := running_pid():
        stop_group(pid)
        PID.unlink(missing_ok=True)
        print("Web + edge dihentikan")
    else:
        print("Web + edge tidak dijalankan lewat make up")
    return subprocess.run([args.edge_python, "tools/dev.py", "stop"], cwd=ROOT).returncode


def status(args: argparse.Namespace) -> int:
    pid = running_pid()
    rows = [
        ("make up", f"jalan (pid {pid})" if pid else "tidak jalan"),
        ("Web", f"jalan, {web_url(args.web_port)}" if answers(web_url(args.web_port)) else "mati"),
        ("Edge", f"jalan, port {args.edge_port}" if answers(edge_url(args.edge_port)) else "mati"),
        ("Postgres lokal", "jalan" if postgres_running() else "mati"),
    ]
    for name, state in rows:
        print(f"{name:<15} {state}")
    return 0


def logs(_: argparse.Namespace) -> int:
    if not LOG.exists():
        print("Belum ada log: jalankan make up dulu")
        return 1
    try:
        with LOG.open(errors="replace") as f:
            print(f.read(), end="")
            while True:
                line = f.readline()
                if line:
                    print(line, end="", flush=True)
                else:
                    time.sleep(0.5)
    except KeyboardInterrupt:
        return 0


def reset(args: argparse.Namespace) -> int:
    print("Ini menghapus .devdata/: database lokal, kunci wajah dev, tanda tangan QC, log.")
    if input("Ketik ya untuk lanjut: ").strip().lower() != "ya":
        print("Dibatalkan")
        return 0
    if code := down(args):
        return code
    shutil.rmtree(DATA, ignore_errors=True)
    print(".devdata/ dihapus; make up berikutnya mengisi ulang data contoh")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("command", choices=["up", "down", "status", "logs", "reset"])
    parser.add_argument("--web-port", type=int, default=8010)
    parser.add_argument("--edge-port", type=int, default=8011)
    parser.add_argument("--make", default="make")
    parser.add_argument("--target", choices=["dev", "prod"], default="dev")
    parser.add_argument("--edge-python", default=sys.executable)
    args = parser.parse_args()
    commands = {"up": up, "down": down, "status": status, "logs": logs, "reset": reset}
    return commands[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
