import asyncio
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from abc import ABC, abstractmethod

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, ListToolsResult, TextContent, Tool

from job_runner import GRACE_SECONDS, write_atomic

JOBS_DIR = os.path.expanduser("~/.local/share/corral/jobs")
SERVERS_DIR = os.path.dirname(os.path.realpath(__file__))
RUNNER = os.path.join(SERVERS_DIR, "job_runner.py")
MAX_MINUTES = float(os.environ.get("CORRAL_MAX_MINUTES") or 15)
SYNC_MAX_MINUTES = 5
RETENTION_DAYS = 7
JOB_ID = re.compile(r"[0-9a-f]{8}")


def resolve_workdir(path: str) -> str:
    """Devuelve la ruta absoluta del workdir o lanza ValueError si daría acceso de más."""
    expanded = os.path.expanduser(path)
    if not os.path.isabs(expanded):
        raise ValueError(f"workdir debe ser una ruta absoluta o empezar por ~: {path!r}")
    resolved = os.path.realpath(expanded)
    home = os.path.realpath(os.path.expanduser("~"))
    # El propio home y cualquier directorio que lo contenga (/, /home)
    if os.path.commonpath([resolved, home]) == resolved:
        raise ValueError(f"workdir demasiado amplio: {resolved}. Usar un subdirectorio")
    # Ahí hay credenciales, encargos ajenos y programas que después se ejecutan sin aislar
    hidden = os.path.relpath(resolved, home).startswith(".") and resolved.startswith(home + os.sep)
    if hidden or os.path.commonpath([resolved, SERVERS_DIR]) in (resolved, SERVERS_DIR):
        raise ValueError(f"workdir no permitido: {resolved}. No puede estar en una carpeta oculta del usuario ni contener los servidores de CORRAL")
    return resolved


def _read(path: str) -> str:
    try:
        with open(path, errors="replace") as f:
            return f.read()
    except FileNotFoundError:
        return ""


class BaseAgentMCP(ABC):
    """Expone un agente de terminal como herramientas MCP.

    Cada encargo tiene su carpeta en JOBS_DIR y nada se comparte entre encargos:

        encargo.md    prompt recibido
        estado.json   agente, workdir, pid de job_runner.py, inicio
        output.md     lo que imprime el agente
        log           su salida de error
        resultado     lo escribe job_runner.py al terminar

    El servidor no guarda estado en memoria: cualquier sesión puede consultar un encargo.
    """

    def __init__(self, agent_name: str, server_name: str, default_workdir: str):
        self.agent_name = agent_name
        self.default_workdir = default_workdir
        self.app = Server(server_name, on_list_tools=self._list_tools, on_call_tool=self._call_tool)
        self._runners: dict = {}  # solo para recoger los procesos terminados
        os.makedirs(JOBS_DIR, mode=0o700, exist_ok=True)
        self._purge()

    # --- Lo que define cada agente ---

    default_variant = ""  # esfuerzo de razonamiento si el encargo no lo indica
    variant_help = "Esfuerzo de razonamiento del modelo."
    exit_reasons: dict = {}  # código de salida -> causa, para los que no sean 0

    @abstractmethod
    def _command(self, prompt_file: str, variant: str) -> list:
        """Orden que ejecuta el encargo. Escribe su respuesta en la salida estándar."""

    def _env(self) -> dict:
        return dict(os.environ)

    # --- Encargos ---

    def _job_dir(self, job_id: str) -> str:
        return os.path.join(JOBS_DIR, job_id)

    def _start(self, prompt: str, workdir: str, minutes: float, variant: str) -> str:
        job_id = uuid.uuid4().hex[:8]
        job_dir = self._job_dir(job_id)
        os.mkdir(job_dir, mode=0o700)
        prompt_file = os.path.join(job_dir, "encargo.md")
        with open(prompt_file, "w") as f:
            f.write(prompt)
        # El vigilante hereda SIGTERM bloqueada y la atiende cuando está listo (ver _cancel)
        previous = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
        try:
            with open(os.path.join(job_dir, "output.md"), "w") as out, open(os.path.join(job_dir, "log"), "w") as log:
                runner = subprocess.Popen(
                    [sys.executable, RUNNER, job_dir, str(minutes * 60), *self._command(prompt_file, variant)],
                    env=self._env(),
                    cwd=workdir,
                    stdin=subprocess.DEVNULL,
                    stdout=out,
                    stderr=log,
                    start_new_session=True,
                )
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, previous)
        self._runners[job_id] = runner
        state = {"agente": self.agent_name, "workdir": workdir, "pid": runner.pid, "inicio": time.time(), "minutos": minutes}
        write_atomic(os.path.join(job_dir, "estado.json"), json.dumps(state, indent=2))
        return job_id

    def _agent(self, job_id: str) -> str:
        """Agente que lleva el encargo, o "" si no consta."""
        try:
            return json.loads(_read(os.path.join(self._job_dir(job_id), "estado.json")))["agente"]
        except (ValueError, KeyError):
            return ""

    def _runner_pid(self, job_id: str) -> "int | None":
        """PID de job_runner.py si sigue vivo. Un PID reutilizado por otro proceso no cuenta."""
        if job_id in self._runners and self._runners[job_id].poll() is not None:
            del self._runners[job_id]
        try:
            pid = json.loads(_read(os.path.join(self._job_dir(job_id), "estado.json")))["pid"]
        except (ValueError, KeyError):
            return None
        command = subprocess.run(["ps", "-ww", "-p", str(pid), "-o", "command="], capture_output=True, text=True).stdout
        return pid if self._job_dir(job_id) in command else None

    def _poll(self, job_id: str) -> str:
        job_dir = self._job_dir(job_id)
        if not JOB_ID.fullmatch(job_id) or not os.path.isdir(job_dir):
            return f"error: job {job_id} no encontrado"
        result_file = os.path.join(job_dir, "resultado")
        result = _read(result_file)
        if not result:
            if self._runner_pid(job_id):
                return "pendiente"
            result = _read(result_file) or "interrumpido"  # pudo terminar entre ambas lecturas

        output = os.path.join(job_dir, "output.md")
        if result == "0" and _read(output).strip():
            return f"listo: {output}"
        if result == "cancelado":
            return f"cancelado. Salida parcial: {output}"
        reason = {
            "0": "el agente terminó sin respuesta",
            "tiempo": "superado el tiempo máximo, encargo detenido",
            "interrumpido": "el encargo se interrumpió sin llegar a terminar",
        }.get(result, f"rc={result}")
        if result in self.exit_reasons:
            reason += f", {self.exit_reasons[result]}"
        log = _read(os.path.join(job_dir, "log"))[-2000:]
        return f"error: {reason}. Salida parcial: {output}\n{log}".rstrip()

    async def _wait(self, job_id: str, seconds: float) -> str:
        limit = time.monotonic() + seconds
        while (answer := self._poll(job_id)) == "pendiente" and time.monotonic() < limit:
            await asyncio.sleep(0.2)
        return answer

    async def _cancel(self, job_id: str) -> str:
        answer = self._poll(job_id)
        if answer != "pendiente":
            return answer
        pid = self._runner_pid(job_id)
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        return await self._wait(job_id, GRACE_SECONDS + 5)

    def _purge(self) -> None:
        """Borra los encargos terminados hace más de RETENTION_DAYS."""
        limit = time.time() - RETENTION_DAYS * 86400
        for job_id in os.listdir(JOBS_DIR):
            job_dir = self._job_dir(job_id)
            try:
                old = os.path.getmtime(job_dir) < limit
            except FileNotFoundError:
                continue  # otra sesión lo está borrando
            if old and JOB_ID.fullmatch(job_id) and self._poll(job_id) != "pendiente":
                shutil.rmtree(job_dir, ignore_errors=True)

    # --- Herramientas MCP ---

    async def _list_tools(self, ctx, params) -> ListToolsResult:
        n = self.agent_name
        wd = self.default_workdir.replace(os.path.expanduser("~"), "~")
        run_schema = {
            "type": "object",
            "properties": {
                "prompt": {"type": "string"},
                "workdir": {"type": "string", "description": f"Directorio de trabajo (default: {wd})"},
                "variant": {"type": "string", "description": self.variant_help},
            },
            "required": ["prompt"],
        }
        job_schema = {"type": "object", "properties": {"job_id": {"type": "string"}}, "required": ["job_id"]}
        answers = '"listo: <ruta>" con el fichero de la respuesta, o "error: ..."'
        return ListToolsResult(tools=[
            Tool(
                name=f"{n}_run",
                description=f"Ejecuta {n} y espera a que termine, {SYNC_MAX_MINUTES} minutos como máximo. Devuelve {answers}.",
                inputSchema=run_schema,
            ),
            Tool(
                name=f"{n}_run_async",
                description=f"Ejecuta {n} en segundo plano, {MAX_MINUTES:g} minutos como máximo, y devuelve un job_id.",
                inputSchema=run_schema,
            ),
            Tool(
                name=f"{n}_done",
                description=f'Consulta un job de {n}_run_async: "pendiente", "cancelado", {answers}.',
                inputSchema=job_schema,
            ),
            Tool(
                name=f"{n}_cancel",
                description=f"Detiene un job de {n}_run_async y todos sus procesos. Lo ya escrito en el workdir se queda.",
                inputSchema=job_schema,
            ),
        ])

    async def _call_tool(self, ctx, params) -> CallToolResult:
        n = self.agent_name
        arguments = params.arguments or {}

        def reply(text: str, is_error: bool = False) -> CallToolResult:
            return CallToolResult(content=[TextContent(type="text", text=text)], isError=is_error)

        if params.name in (f"{n}_run", f"{n}_run_async"):
            try:
                workdir = resolve_workdir(arguments.get("workdir") or self.default_workdir)
            except ValueError as e:
                return reply(f"error: {e}", is_error=True)
            os.makedirs(workdir, exist_ok=True)
            sync = params.name == f"{n}_run"
            minutes = min(SYNC_MAX_MINUTES, MAX_MINUTES) if sync else MAX_MINUTES
            job_id = self._start(arguments["prompt"], workdir, minutes, arguments.get("variant") or self.default_variant)
            if not sync:
                return reply(job_id)
            return reply(await self._wait(job_id, minutes * 60 + GRACE_SECONDS + 5))

        if params.name in (f"{n}_done", f"{n}_cancel"):
            job_id = arguments["job_id"]
            owner = self._agent(job_id) if JOB_ID.fullmatch(job_id) else ""
            if owner and owner != n:
                return reply(f"error: el job {job_id} es de {owner}: usar {params.name.replace(n, owner, 1)}")
            return reply(self._poll(job_id) if params.name == f"{n}_done" else await self._cancel(job_id))
        raise ValueError(f"Herramienta desconocida: {params.name}")

    async def main(self):
        async with stdio_server() as (read_stream, write_stream):
            await self.app.run(read_stream, write_stream, self.app.create_initialization_options())


def run(agent: BaseAgentMCP):
    asyncio.run(agent.main())
