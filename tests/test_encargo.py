"""Qué recibe el agente: workdir, modelo, esfuerzo y contrato."""
import os

import pytest

from conftest import answer_text


@pytest.mark.parametrize("workdir", ["/", "~", "~/", "~/x/..", "relativo", "enlace-al-home", "padre-del-home"])
def test_workdir_rechazado(corral, workdir):
    home = os.path.expanduser("~")
    link = corral.tmp_path / "enlace"
    link.symlink_to(home)
    workdir = {"enlace-al-home": str(link), "padre-del-home": os.path.dirname(home)}.get(workdir, workdir)
    for tool in ("run", "run_async"):
        assert corral.call(tool, prompt="echo hola", workdir=workdir).startswith("error: workdir")
    assert not list(corral.job_dir("").glob("*")), "se ha llegado a lanzar un encargo"


def test_workdir_con_virgulilla_se_expande_y_se_crea(corral):
    expected = os.path.realpath(os.path.expanduser("~/proyecto/nuevo"))
    assert answer_text(corral.run("pwd", workdir="~/proyecto/nuevo")).strip() == expected


def test_workdir_por_defecto(corral):
    expected = os.path.realpath(os.path.expanduser("~/misRepos/corral/opencode"))
    assert answer_text(corral.call("run", prompt="pwd")).strip() == expected


@pytest.mark.parametrize("agent", ["opencode", "vibe"])
def test_cada_gallina_solo_atiende_sus_encargos(corral, agent):
    other = corral.session({"opencode": "vibe", "vibe": "opencode"}[agent])
    job = corral.start("sleep 60")
    for tool in ("done", "cancel"):
        assert other.call(tool, job_id=job) == f"error: el job {job} es de {agent}: usar {agent}_{tool}"
    assert corral.done(job) == "pendiente"
    assert corral.cancel(job).startswith("cancelado")


def test_variant_por_defecto_y_por_encargo(corral):
    answer_text(corral.run("echo hecho"))
    args = corral.fake_args()
    assert args[args.index("--variant") + 1] == "low"
    answer_text(corral.wait(corral.start("echo hecho", variant="high")))
    args = corral.fake_args()
    assert args[args.index("--variant") + 1] == "high"


def test_modelo_configurable(corral, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_MODEL", "local/qwen")
    answer_text(corral.run("echo hecho"))
    args = corral.fake_args()
    assert args[args.index("-m") + 1] == "local/qwen"


def test_el_prompt_llega_literal(corral):
    prompt = "echo hecho # \"comillas\" $HOME `pwd` ñ\nsegunda=línea"
    answer_text(corral.run(prompt))
    assert "\n".join(corral.fake_args()).endswith(prompt)


def test_el_agente_se_lanza_con_el_contrato_y_sin_las_normas_globales(corral):
    """Comprueba lo que CORRAL le pasa a OpenCode, no lo que OpenCode hace con ello."""
    answer_text(corral.run("echo hecho"))
    env = corral.fake_env()
    assert os.path.getsize(os.path.join(env["OPENCODE_CONFIG_DIR"], "AGENTS.md")) > 0
    assert env["OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"] == "1"
