"""Prueba los servidores y los wrappers reales con un `opencode` y un `vibe` falsos: sin red ni modelo.

El agente falso ejecuta el prompt como órdenes de bash, de modo que cada test
decide qué imprime el agente, cuánto tarda y con qué código sale.
"""
import asyncio
import base64
import importlib
import json
import os
import shutil
import signal
import sys
import time
from types import SimpleNamespace

import pytest

FAKE_AGENT = """#!/usr/bin/env bash
echo "@args $(printf '%s\\n' "$@" | base64 -w0)" >&2
echo "@env $(env | base64 -w0)" >&2
last="${@: -1}"
eval "${last#--prompt=}"
"""
SERVERS = {"opencode": "OpenCodeMCP", "vibe": "VibeMCP"}
# Dónde guarda cada agente su credencial, y un texto que la reconoce
CREDENTIALS = {
    "opencode": (".local/share/opencode/auth.json", "testigo-de-opencode"),
    "vibe": (".config/corral/vibe.env", "testigo-de-vibe"),
}


class Corral:
    """Una sesión de Claude Code. `session()` abre otra; `restart()` cambia a una nueva."""

    def __init__(self, agent, tmp_path):
        self.agent = agent
        self.tmp_path = tmp_path
        self.workdir = tmp_path / "workdir"
        self.restart()

    def session(self, agent=None):
        return Corral(agent or self.agent, self.tmp_path)

    def restart(self):
        self.module = importlib.import_module(f"{self.agent}_mcp")
        self.server = getattr(self.module, SERVERS[self.agent])()

    def call(self, tool, **arguments):
        params = SimpleNamespace(name=f"{self.agent}_{tool}", arguments=arguments)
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


def credential(home, agent):
    """Guarda la credencial del agente donde la espera su wrapper."""
    path, mark = CREDENTIALS[agent]
    (home / path).parent.mkdir(parents=True, exist_ok=True)
    (home / path).write_text(f"MISTRAL_API_KEY={mark}\n")
    return home / path


@pytest.fixture
def agent():
    """La gallina que se prueba. test_aislamiento.py la sustituye para probarlas todas."""
    return "opencode"


@pytest.fixture
def corral(tmp_path, monkeypatch, agent):
    home = tmp_path / "home"
    (home / ".config/opencode").mkdir(parents=True)
    # Cada una en su entorno, como en una instalación real
    bins = {"opencode": tmp_path / "node/bin", "vibe": tmp_path / "vibe-venv/bin"}
    for name, bin_dir in bins.items():
        bin_dir.mkdir(parents=True)
        (bin_dir / name).write_text(FAKE_AGENT)
        (bin_dir / name).chmod(0o755)
    (tmp_path / "vibe-venv/pyvenv.cfg").touch()
    if agent == "vibe":
        credential(home, "vibe")

    for name in [n for n in os.environ if n.startswith(("CORRAL_", "VIBE_", "OPENCODE_"))]:
        monkeypatch.delenv(name)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("NVM_DIR", str(tmp_path / "sin-nvm"))  # nvm antepondría el opencode real
    monkeypatch.setenv("PATH", f"{bins['opencode']}:{bins['vibe']}:{os.environ['PATH']}")
    # Marca de los procesos del test. Los wrappers no la dejarían pasar sin permiso
    monkeypatch.setenv("CORRAL_TEST", str(tmp_path))
    for name in bins:
        monkeypatch.setenv(f"CORRAL_{name.upper()}_ENV", "CORRAL_TEST")
        assert shutil.which(name) == str(bins[name] / name)

    # Se importan de nuevo para que lean este entorno
    for name in ("base", "job_runner", "opencode_mcp", "vibe_mcp"):
        sys.modules.pop(name, None)
    import base

    assert base.JOBS_DIR.startswith(str(home))
    yield Corral(agent, tmp_path)

    # Ningún proceso del test debe sobrevivirle: todos llevan su tmp_path en el entorno
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open(f"/proc/{pid}/environ", "rb") as f:
                ours = f"CORRAL_TEST={tmp_path}\0".encode() in f.read()
            if ours and int(pid) != os.getpid():
                os.kill(int(pid), signal.SIGKILL)
        except (PermissionError, FileNotFoundError, ProcessLookupError):
            pass
