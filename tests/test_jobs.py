"""Ciclo de vida de un encargo: lanzar, consultar, terminar, cancelar y sobrevivir a reinicios."""
import os
import signal
import time

import pytest

from conftest import alive, answer_text, host_pid, wait_until

# Espera a que el test cree `seguir`, con límite por si el test falla
WAIT = "for i in $(seq 500); do [ -e seguir ] && break; sleep 0.02; done"


# --- Resultado ---

@pytest.mark.parametrize("mode", ["sync", "async"])
class TestResultado:
    def launch(self, corral, mode, prompt):
        return corral.run(prompt) if mode == "sync" else corral.wait(corral.start(prompt))

    def test_ok_devuelve_la_ruta_de_la_respuesta(self, corral, mode):
        assert answer_text(self.launch(corral, mode, "echo hola")) == "hola\n"

    def test_error_incluye_codigo_y_log(self, corral, mode):
        answer = self.launch(corral, mode, "echo detalle >&2; exit 3")
        assert answer.startswith("error: rc=3")
        assert "detalle" in answer

    def test_respuesta_vacia_no_es_un_exito(self, corral, mode):
        assert self.launch(corral, mode, "true").startswith("error: el agente terminó sin respuesta")


def test_pendiente_y_luego_listo(corral):
    job = corral.start(WAIT + "; echo hola")
    assert corral.done(job) == "pendiente"
    (corral.workdir / "seguir").touch()
    assert answer_text(corral.wait(job)) == "hola\n"


@pytest.mark.parametrize("prompt", ["echo hola", "exit 3"])
def test_job_resuelto_responde_siempre_lo_mismo(corral, prompt):
    job = corral.start(prompt)
    answer = corral.wait(job)
    assert corral.done(job) == answer
    corral.restart()
    assert corral.done(job) == answer


@pytest.mark.parametrize("job_id", ["deadbeef", "", ".", "..", "../jobs", "/tmp", "DEADBEEF"])
def test_job_inexistente_o_con_id_invalido(corral, job_id):
    for tool in ("done", "cancel"):
        assert corral.call(tool, job_id=job_id) == f"error: job {job_id} no encontrado"


# --- Nada compartido entre encargos ---

def test_dos_jobs_en_el_mismo_workdir_conservan_su_respuesta(corral):
    job_a = corral.start(WAIT + "; echo A")
    job_b = corral.start("echo B")
    assert answer_text(corral.wait(job_b)) == "B\n"
    (corral.workdir / "seguir").touch()
    assert answer_text(corral.wait(job_a)) == "A\n"
    assert answer_text(corral.done(job_b)) == "B\n"


def test_el_agente_puede_escribir_su_propio_output_md(corral):
    answer = corral.run("seq 1 9 > output.md; echo Hecho")
    assert answer_text(answer) == "Hecho\n"
    assert (corral.workdir / "output.md").read_text().split() == list("123456789")


def test_el_workdir_solo_contiene_lo_que_escribe_el_agente(corral):
    corral.run("touch entregable; echo Hecho")
    assert os.listdir(corral.workdir) == ["entregable"]


def test_dos_sesiones_ven_los_encargos_de_la_otra(corral):
    other = corral.session()
    job_a, job_b = corral.start(WAIT + "; echo A"), other.start(WAIT + "; echo B")
    third = corral.session()
    assert [third.done(job_a), third.done(job_b)] == ["pendiente", "pendiente"]
    (corral.workdir / "seguir").touch()
    assert (answer_text(other.wait(job_a)), answer_text(corral.wait(job_b))) == ("A\n", "B\n")


def test_las_carpetas_de_jobs_son_privadas(corral):
    job = corral.start("echo hola")
    corral.wait(job)
    assert corral.job_dir(job).stat().st_mode & 0o077 == 0
    assert corral.job_dir(job).parent.stat().st_mode & 0o077 == 0


# --- Reinicio del servidor ---

def test_reinicio_con_encargo_en_marcha(corral):
    job = corral.start(WAIT + "; echo hola")
    corral.restart()
    assert corral.done(job) == "pendiente"
    (corral.workdir / "seguir").touch()
    assert answer_text(corral.wait(job)) == "hola\n"


def test_reinicio_no_da_por_bueno_un_job_fallido_con_salida_parcial(corral):
    job = corral.start("echo 'Paso 1'; exit 3")
    wait_until((corral.job_dir(job) / "resultado").exists)
    corral.restart()
    assert corral.done(job).startswith("error: rc=3")


def test_vigilante_muerto_sin_resultado_es_un_encargo_interrumpido(corral):
    job = corral.start("echo 'Paso 1'; " + WAIT)
    os.kill(corral.state(job)["pid"], signal.SIGKILL)
    assert corral.wait(job).startswith("error: el encargo se interrumpió")
    corral.restart()
    assert corral.done(job).startswith("error: el encargo se interrumpió")


def test_un_pid_reutilizado_por_otro_proceso_no_cuenta_como_vivo(corral):
    job = corral.start(WAIT)
    state = (corral.job_dir(job) / "estado.json").read_text()
    pid = corral.state(job)["pid"]
    os.kill(pid, signal.SIGKILL)
    (corral.job_dir(job) / "estado.json").write_text(state.replace(str(pid), str(os.getpid())))
    assert corral.wait(job).startswith("error: el encargo se interrumpió")


# --- Cancelación y tiempo máximo ---

# Tres descendientes difíciles: uno en su propio grupo, como los que crea OpenCode, otro
# que además ha perdido a su padre y otro que ignora SIGTERM
STUBBORN = """
setsid sleep 60 & echo $! > nieto
setsid bash -c 'sleep 60 & echo $! > huerfano' & wait $!
bash -c 'trap "" TERM; echo $$ > terco; while :; do sleep 0.1; done' &
echo 'Paso 1'; wait
"""


def grandchildren(corral):
    files = [corral.workdir / name for name in ("nieto", "huerfano", "terco")]
    wait_until(lambda: all(f.exists() and f.read_text().strip() for f in files))
    pids = [host_pid(corral.tmp_path, int(f.read_text())) for f in files]
    assert all(alive(p) for p in pids)
    return pids


def test_cancelar_detiene_tambien_a_los_descendientes(corral):
    job = corral.start(STUBBORN)
    pids = grandchildren(corral)
    assert corral.cancel(job).startswith("cancelado")
    assert not any(alive(p) for p in pids)
    corral.restart()
    assert corral.done(job).startswith("cancelado")


def test_cancelar_desde_otra_sesion(corral):
    job = corral.start(WAIT)
    other = corral.session()
    assert other.cancel(job).startswith("cancelado")
    assert corral.done(job).startswith("cancelado")


def test_cancelar_un_job_terminado_no_cambia_su_resultado(corral):
    job = corral.start("echo hola")
    answer = corral.wait(job)
    assert corral.cancel(job) == answer


def test_tiempo_maximo_detiene_el_encargo_y_sus_descendientes(corral, monkeypatch):
    base = __import__("base")
    monkeypatch.setattr(base, "MAX_MINUTES", 1 / 60)
    job = corral.start(STUBBORN)
    pids = grandchildren(corral)
    answer = corral.wait(job)
    assert answer.startswith("error: superado el tiempo máximo")
    assert not any(alive(p) for p in pids)


def test_tiempo_maximo_sincrono(corral, monkeypatch):
    monkeypatch.setattr(__import__("base"), "SYNC_MAX_MINUTES", 0.5 / 60)
    assert corral.run(WAIT).startswith("error: superado el tiempo máximo")


def test_si_el_agente_no_se_puede_ejecutar_queda_constancia(corral, monkeypatch):
    monkeypatch.setattr(corral.server, "_command", lambda prompt_file, **kwargs: ["/no/existe"])
    answer = corral.wait(corral.start("echo hola"))
    assert answer.startswith("error: el encargo se interrumpió")
    assert "/no/existe" in answer


# --- Limpieza ---

def test_se_borran_solo_los_terminados_hace_mas_de_siete_dias(corral):
    old, recent, running = corral.start("echo a"), corral.start("echo b"), corral.start(WAIT)
    corral.wait(old), corral.wait(recent)
    foreign = corral.job_dir("no-es-un-job")
    foreign.mkdir()
    eight_days_ago = time.time() - 8 * 86400
    for path in (corral.job_dir(old), corral.job_dir(running), foreign):
        os.utime(path, (eight_days_ago, eight_days_ago))
    corral.restart()
    assert "no encontrado" in corral.done(old)
    assert corral.done(recent).startswith("listo")
    assert corral.done(running) == "pendiente"
    assert foreign.exists()
