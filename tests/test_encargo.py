"""Qué recibe el agente: workdir, modelo, esfuerzo y contrato."""
import os

import pytest


@pytest.mark.parametrize("workdir", ["/", "~", "~/", "~/x/..", "relativo", "enlace-al-home", "padre-del-home"])
def test_workdir_rechazado(corral, workdir):
    home = os.path.expanduser("~")
    link = corral.tmp_path / "enlace"
    link.symlink_to(home)
    workdir = {"enlace-al-home": str(link), "padre-del-home": os.path.dirname(home)}.get(workdir, workdir)
    for tool in ("run", "run_async"):
        assert corral.call(tool, prompt="echo hola", workdir=workdir).startswith("error: workdir")
    assert not (corral.tmp_path / "args").exists(), "el agente ha llegado a ejecutarse"


def test_workdir_con_virgulilla_se_expande_y_se_crea(corral):
    assert corral.run("pwd", workdir="~/proyecto/nuevo") == "ok"
    expected = os.path.realpath(os.path.expanduser("~/proyecto/nuevo"))
    assert open(os.path.join(expected, "output.md")).read().strip() == expected


def test_workdir_por_defecto(corral):
    assert corral.call("run", prompt="echo hola") == "ok"
    assert os.path.exists(os.path.expanduser("~/misRepos/corral/opencode/output.md"))


def test_variant_por_defecto_y_por_encargo(corral):
    assert corral.run("true") == "ok"
    args = corral.fake_args()
    assert args[args.index("--variant") + 1] == "low"
    corral.wait(corral.start("true", variant="high"))
    args = corral.fake_args()
    assert args[args.index("--variant") + 1] == "high"


def test_modelo_configurable(corral, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_MODEL", "local/qwen")
    assert corral.run("true") == "ok"
    args = corral.fake_args()
    assert args[args.index("-m") + 1] == "local/qwen"


def test_el_prompt_llega_literal(corral):
    prompt = "true # \"comillas\" $HOME `pwd` ñ\nsegunda=línea"
    assert corral.run(prompt) == "ok"
    assert "\n".join(corral.fake_args()).endswith(prompt)


def test_el_agente_se_lanza_con_el_contrato_y_sin_las_normas_globales(corral):
    """Comprueba lo que CORRAL le pasa a OpenCode, no lo que OpenCode hace con ello."""
    assert corral.run("true") == "ok"
    env = corral.fake_env()
    assert os.path.getsize(os.path.join(env["OPENCODE_CONFIG_DIR"], "AGENTS.md")) > 0
    assert env["OPENCODE_DISABLE_CLAUDE_CODE_PROMPT"] == "1"
