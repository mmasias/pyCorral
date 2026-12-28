"""Prueba el servidor y el wrapper reales con un `opencode` falso: sin red ni modelo.

El `opencode` falso ejecuta el prompt como órdenes de bash, de modo que cada test
decide qué imprime el agente, cuánto tarda y con qué código sale.
"""
import asyncio
import base64
import json
import os
import shutil
import signal
import sys
import time
from types import SimpleNamespace

import pytest

FAKE_OPENCODE = """#!/usr/bin/env bash
echo "@args $(printf '%s\\n' "$@" | base64 -w0)" >&2
echo "@env $(env | base64 -w0)" >&2
eval "${@: -1}"
"""


class Corral:
    """Una sesión de Claude Code. `session()` abre otra; `restart()` cambia a una nueva."""

    def __init__(self, module, tmp_path):
        self.module = module
        self.tmp_path = tmp_path
        self.workdir = tmp_path / "workdir"
        self.server = module.OpenCodeMCP()

    def session(self):
        return Corral(self.module, self.tmp_path)

    def restart(self):
        self.server = self.module.OpenCodeMCP()

    def call(self, tool, **arguments):
        params = SimpleNamespace(name=f"opencode_{tool}", arguments=arguments)
        result = asyncio.run(self.server._call_tool(None, params))
        return result.content[0].text

    def run(self, prompt, workdir=None, **kwargs):
        return self.call("run", prompt=prompt, workdir=str(workdir or self.workdir), **kwargs)

    def start(self, prompt, workdir=None, **kwargs):
        return self.call("run_async", prompt=prompt, workdir=str(workdir or self.workdir), **kwargs)

    def done(self, job_id):
        return self.call("done", job_id=job_id)

    def cancel(self, job_id):
        return self.call("cancel", job_id=job_id)

    def wait(self, job_id, timeout=15):
        limit = time.monotonic() + timeout
        while (answer := self.done(job_id)) == "pendiente":
            assert time.monotonic() < limit, f"job {job_id} sin terminar en {timeout} s"
            time.sleep(0.02)
        return answer

    def job_dir(self, job_id):
        return self.home / ".local/share/corral/jobs" / job_id

    def state(self, job_id):
        return json.loads((self.job_dir(job_id) / "estado.json").read_text())

    @property
    def home(self):
        return self.tmp_path / "home"

    def fake_args(self):
        return self._received("@args").splitlines()

    def fake_env(self):
        return dict(l.split("=", 1) for l in self._received("@env").splitlines() if "=" in l)

    def _received(self, mark):
        """Lo que recibió el último agente lanzado. Sale por su log: está aislado y no puede
        escribir fuera del workdir."""
        logs = sorted(self.job_dir("").glob("*/log"), key=lambda p: p.stat().st_mtime_ns)
        line = next(l for l in logs[-1].read_text().splitlines() if l.startswith(mark))
        return base64.b64decode(line.split()[1]).decode()


def answer_text(answer):
    """Contenido del fichero que indica una respuesta "listo: <ruta>"."""
    status, _, path = answer.partition(": ")
    assert status == "listo", answer
    with open(path) as f:
        return f.read()


def wait_until(condition, timeout=10):
    limit = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < limit, "condición no cumplida a tiempo"
        time.sleep(0.02)


def alive(pid):
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        return False


def host_pid(tmp_path, inner):
    """PID real de un proceso del encargo. Aislado, el agente ve otra numeración."""
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                ours = f"CORRAL_TEST={tmp_path}\0".encode() in f.read()
            with open(f"/proc/{pid}/status") as f:
                numbers = next(l for l in f if l.startswith("NSpid")).split()[1:]
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            continue
        if ours and len(numbers) > 1 and int(numbers[-1]) == inner:
            return int(pid)
    raise AssertionError(f"no se encuentra el proceso {inner} del encargo")


@pytest.fixture
def corral(tmp_path, monkeypatch):
    home = tmp_path / "home"
    bin_dir = tmp_path / "node" / "bin"
    (home / ".config/opencode").mkdir(parents=True)
    bin_dir.mkdir(parents=True)
    fake = bin_dir / "opencode"
    fake.write_text(FAKE_OPENCODE)
    fake.chmod(0o755)

    for name in ("CORRAL_OPENCODE_MODEL", "CORRAL_OPENCODE_VARIANT", "CORRAL_MAX_MINUTES",
                 "CORRAL_OPENCODE_SANDBOX", "CORRAL_OPENCODE_READ"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("NVM_DIR", str(tmp_path / "sin-nvm"))  # nvm antepondría el opencode real
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("CORRAL_TEST", str(tmp_path))
    assert shutil.which("opencode") == str(fake)

    # Se importan de nuevo para que lean este entorno
    for name in ("base", "job_runner", "opencode_mcp"):
        sys.modules.pop(name, None)
    import base
    import opencode_mcp

    assert base.JOBS_DIR.startswith(str(home))
    c = Corral(opencode_mcp, tmp_path)
    yield c

    # Ningún proceso del test debe sobrevivirle: todos llevan su tmp_path en el entorno
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                ours = f"CORRAL_TEST={tmp_path}\0".encode() in f.read()
            if ours and int(pid) != os.getpid():
                os.kill(int(pid), signal.SIGKILL)
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
