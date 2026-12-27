"""Prueba el servidor y el wrapper reales con un `opencode` falso: sin red ni modelo.

El `opencode` falso ejecuta el prompt como órdenes de bash, de modo que cada test
decide qué imprime el agente, cuánto tarda y con qué código sale.
"""
import asyncio
import glob
import os
import shutil
import sys
import time
from types import SimpleNamespace

import pytest

FAKE_OPENCODE = """#!/usr/bin/env bash
printf '%s\\n' "$@" > "$FAKE_ARGS"
env > "$FAKE_ENV"
eval "${@: -1}"
"""


class Corral:
    """Una instancia del servidor. `restart()` simula reiniciar Claude Code."""

    def __init__(self, module, tmp_path):
        self.module = module
        self.tmp_path = tmp_path
        self.workdir = tmp_path / "workdir"
        self.procs = []
        self.job_ids = []
        self.server = module.OpenCodeMCP()

    def restart(self):
        self.server = self.module.OpenCodeMCP()

    def call(self, tool, **arguments):
        params = SimpleNamespace(name=f"opencode_{tool}", arguments=arguments)
        result = asyncio.run(self.server._call_tool(None, params))
        return result.content[0].text

    def run(self, prompt, workdir=None, **kwargs):
        return self.call("run", prompt=prompt, workdir=str(workdir or self.workdir), **kwargs)

    def start(self, prompt, workdir=None, **kwargs):
        started = self.tmp_path / "args"
        started.unlink(missing_ok=True)
        job_id = self.call("run_async", prompt=prompt, workdir=str(workdir or self.workdir), **kwargs)
        self.job_ids.append(job_id)
        proc = self.server._jobs[job_id][0]
        self.procs.append(proc)
        # Hasta que el agente arranca, /proc puede mostrar vacío el nombre del wrapper
        while proc.poll() is None and not started.exists():
            time.sleep(0.001)
        return job_id

    def done(self, job_id):
        return self.call("done", job_id=job_id)

    def wait(self, job_id, timeout=10):
        limit = time.monotonic() + timeout
        while (answer := self.done(job_id)) == "pendiente":
            assert time.monotonic() < limit, f"job {job_id} sin terminar en {timeout} s"
            time.sleep(0.02)
        return answer

    def output(self, workdir=None):
        return ((workdir or self.workdir) / "output.md").read_text()

    def fake_args(self):
        return (self.tmp_path / "args").read_text().splitlines()

    def fake_env(self):
        return dict(l.split("=", 1) for l in (self.tmp_path / "env").read_text().splitlines() if "=" in l)


@pytest.fixture
def corral(tmp_path, monkeypatch):
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    home.mkdir()
    bin_dir.mkdir()
    fake = bin_dir / "opencode"
    fake.write_text(FAKE_OPENCODE)
    fake.chmod(0o755)

    for name in ("CORRAL_OPENCODE_MODEL", "CORRAL_OPENCODE_VARIANT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("NVM_DIR", str(tmp_path / "sin-nvm"))  # nvm antepondría el opencode real
    monkeypatch.setenv("PATH", f"{bin_dir}:{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_ARGS", str(tmp_path / "args"))
    monkeypatch.setenv("FAKE_ENV", str(tmp_path / "env"))
    assert shutil.which("opencode") == str(fake)

    # Se importan de nuevo para que lean este entorno
    for name in ("base", "opencode_mcp"):
        sys.modules.pop(name, None)
    import base
    import opencode_mcp

    assert base.CORRAL_DATA_DIR.startswith(str(home))
    c = Corral(opencode_mcp, tmp_path)
    yield c

    # Libera a los agentes que sigan esperando: matar el wrapper no los detiene
    for directory in tmp_path.iterdir():
        if directory.is_dir():
            (directory / "seguir").touch()
    for proc in c.procs:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
    leftovers = [f"/tmp/opencode_sync_{os.getpid()}.log", f"/tmp/opencode_prompt_{os.getpid()}.txt"]
    for job_id in c.job_ids:
        leftovers += glob.glob(f"/tmp/opencode_*_{job_id}.*")
    for path in leftovers:
        if os.path.exists(path):
            os.remove(path)
