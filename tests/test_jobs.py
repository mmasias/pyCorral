"""Ciclo de vida de un encargo: lanzar, consultar, terminar y recuperar tras un reinicio."""
import json
import os

import pytest

# Espera a que el test cree `seguir`; con límite, para no dejar procesos si el test falla
WAIT = "for i in $(seq 500); do [ -e seguir ] && break; sleep 0.02; done"


def finish(corral, job_id):
    """Espera al proceso sin consultar el job: el servidor aún no sabe que ha acabado."""
    corral.server._jobs[job_id][0].wait(timeout=10)


# --- Síncrono ---

def test_sync_ok(corral):
    assert corral.run("echo hola") == "ok"
    assert corral.output() == "hola\n"


def test_sync_error_incluye_codigo_y_log(corral):
    answer = corral.run("echo detalle >&2; exit 3")
    assert answer.startswith("error (rc=3)")
    assert "detalle" in answer


# --- Asíncrono ---

def test_async_pendiente_y_luego_listo(corral):
    job = corral.start(WAIT + "; echo hola")
    assert corral.done(job) == "pendiente"
    (corral.workdir / "seguir").touch()
    assert corral.wait(job) == "listo"
    assert corral.output() == "hola\n"


def test_async_error_incluye_codigo_y_log(corral):
    answer = corral.wait(corral.start("echo detalle >&2; exit 3"))
    assert answer.startswith("error: rc=3")
    assert "detalle" in answer


@pytest.mark.parametrize("prompt, expected", [("echo hola", "listo"), ("exit 3", "error")])
def test_job_resuelto_se_puede_volver_a_consultar(corral, prompt, expected):
    job = corral.start(prompt)
    corral.wait(job)
    assert corral.done(job) == expected


def test_job_inexistente(corral):
    assert corral.done("nada") == "error: job nada no encontrado"


def test_dos_jobs_con_workdir_propio_no_se_mezclan(corral):
    a, b = corral.tmp_path / "a", corral.tmp_path / "b"
    job_a, job_b = corral.start("echo A", a), corral.start("echo B", b)
    assert (corral.wait(job_a), corral.wait(job_b)) == ("listo", "listo")
    assert (corral.output(a), corral.output(b)) == ("A\n", "B\n")


# --- Reinicio del servidor ---

def test_reinicio_con_proceso_vivo(corral):
    job = corral.start(WAIT + "; echo hola")
    proc = corral.server._jobs[job][0]
    corral.restart()
    assert corral.done(job) == "pendiente"
    (corral.workdir / "seguir").touch()
    proc.wait(timeout=10)
    assert corral.done(job) == "listo"


def test_reinicio_con_proceso_vivo_que_muere_sin_respuesta(corral):
    job = corral.start(WAIT + "; echo detalle >&2; exit 3")
    proc = corral.server._jobs[job][0]
    corral.restart()
    (corral.workdir / "seguir").touch()
    proc.wait(timeout=10)
    answer = corral.done(job)
    assert answer.startswith("error: proceso terminó sin output")
    assert "detalle" in answer


def test_reinicio_con_log_borrado(corral):
    job = corral.start(WAIT + "; exit 3")
    proc = corral.server._jobs[job][0]
    corral.restart()
    (corral.workdir / "seguir").touch()
    proc.wait(timeout=10)
    os.remove(f"/tmp/opencode_job_{job}.log")
    assert "log eliminado" in corral.done(job)


@pytest.mark.parametrize("prompt, expected", [("echo hola", "listo"), ("exit 3", "error")])
def test_reinicio_con_proceso_ya_terminado(corral, prompt, expected):
    job = corral.start(prompt)
    finish(corral, job)
    corral.restart()
    assert corral.done(job) == expected


def test_reinicio_olvida_los_jobs_resueltos(corral):
    job = corral.start("echo hola")
    corral.wait(job)
    corral.restart()
    with open(corral.server._jobs_path()) as f:
        assert json.load(f) == {}
    assert "no encontrado" in corral.done(job)


def test_estado_corrupto_no_impide_arrancar(corral):
    with open(corral.server._jobs_path(), "w") as f:
        f.write("{a medias")
    corral.restart()
    assert corral.wait(corral.start("echo hola")) == "listo"


# --- Fallos conocidos. xfail_strict: al corregirlos, estos tests avisan para quitar la marca ---

@pytest.mark.xfail(reason="#26: output.md compartido")
def test_dos_jobs_en_el_mismo_workdir_conservan_su_respuesta(corral):
    job_a = corral.start("echo AAAA")
    corral.wait(job_a)
    corral.wait(corral.start("echo B"))
    assert "AAAA" in corral.output()


@pytest.mark.xfail(reason="#26: el agente y el servidor escriben el mismo output.md")
def test_el_agente_puede_escribir_su_propio_output_md(corral):
    corral.wait(corral.start("seq 1 9 > output.md; echo Hecho"))
    assert "1\n2\n3\n" in corral.output()


@pytest.mark.xfail(reason="#26: tras un reinicio, cualquier texto en output.md cuenta como éxito")
def test_reinicio_no_da_por_bueno_un_job_fallido_con_salida_parcial(corral):
    job = corral.start("echo 'Paso 1'; exit 3")
    finish(corral, job)
    corral.restart()
    assert corral.done(job).startswith("error")


@pytest.mark.xfail(reason="#26: dos sesiones comparten jobs_opencode.json")
def test_dos_sesiones_no_se_pisan_el_estado(corral):
    first = corral.server
    corral.restart()
    second = corral.server
    corral.server = first
    job_a = corral.start(WAIT)
    corral.server = second
    corral.start(WAIT)
    corral.restart()
    assert corral.done(job_a) == "pendiente"


@pytest.mark.xfail(reason="#26: una respuesta vacía se da por buena")
def test_respuesta_vacia_no_es_un_exito(corral):
    assert corral.wait(corral.start("true")).startswith("error")
