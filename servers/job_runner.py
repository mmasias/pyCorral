"""Vigila un encargo: aplica el tiempo máximo, atiende la cancelación y anota el resultado.

Uso: job_runner.py <carpeta-del-job> <segundos> <orden>...

Es un proceso aparte del servidor MCP para que el encargo siga controlado aunque se
cierre Claude Code. Escribe en `resultado` el código de salida, `tiempo`, `cancelado` o
`interrumpido` si falla el propio vigilante.
"""
import ctypes
import os
import signal
import subprocess
import sys
import time
import traceback

GRACE_SECONDS = 5


def adopt_orphans() -> None:
    """En Linux, los procesos del encargo que pierdan a su padre pasan a colgar de este."""
    if sys.platform == "linux":
        PR_SET_CHILD_SUBREAPER = 36
        ctypes.CDLL(None).prctl(PR_SET_CHILD_SUBREAPER, 1, 0, 0, 0)


def _descendants() -> set:
    """Procesos vivos que cuelgan de este. Con ps, que sirve en Linux y macOS."""
    ps = subprocess.Popen(["ps", "-axo", "pid=,ppid=,stat="], stdout=subprocess.PIPE, text=True)
    rows = [line.split() for line in ps.communicate()[0].splitlines()]
    children = {}
    for pid, ppid, stat in rows:
        if not stat.startswith("Z") and int(pid) != ps.pid:
            children.setdefault(int(ppid), []).append(int(pid))
    found = [os.getpid()]
    for pid in found:  # la lista crece mientras se recorre
        found += children.get(pid, [])
    return set(found[1:])


def _signal_all(pids, signum) -> None:
    for pid in pids:
        try:
            os.kill(pid, signum)
        except ProcessLookupError:
            pass


def kill_descendants() -> None:
    """Detiene todos los procesos del encargo.

    No basta con el grupo de procesos: OpenCode lanza sus órdenes en grupos propios.
    """
    known = _descendants()
    _signal_all(known, signal.SIGTERM)
    limit = time.monotonic() + GRACE_SECONDS
    while time.monotonic() < limit:
        time.sleep(0.1)
        alive = _descendants()
        if not alive:
            return
        _signal_all(alive - known, signal.SIGTERM)  # nacidos entretanto
        known |= alive
    while alive := _descendants():
        _signal_all(alive, signal.SIGKILL)
        time.sleep(0.05)


def write_atomic(path: str, text: str) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w") as f:
        f.write(text)
    os.replace(tmp, path)


def main() -> None:
    job_dir, seconds, *command = sys.argv[1:]
    cancelled = []
    signal.signal(signal.SIGTERM, lambda *_: cancelled.append(True))
    # base.py lanza este proceso con SIGTERM bloqueada: una cancelación inmediata espera aquí
    signal.pthread_sigmask(signal.SIG_UNBLOCK, [signal.SIGTERM])

    result = "interrumpido"
    try:
        adopt_orphans()
        limit = time.monotonic() + float(seconds)
        proc = subprocess.Popen(command, stdin=subprocess.DEVNULL, start_new_session=True)
        while result == "interrumpido":
            try:
                result = str(proc.wait(timeout=0.2))
            except subprocess.TimeoutExpired:
                if cancelled:
                    result = "cancelado"
                elif time.monotonic() > limit:
                    result = "tiempo"
        if result in ("cancelado", "tiempo"):
            kill_descendants()
    except Exception:
        traceback.print_exc()  # al log, antes de dar el encargo por terminado
        result = "interrumpido"
    write_atomic(os.path.join(job_dir, "resultado"), result)


if __name__ == "__main__":
    main()
