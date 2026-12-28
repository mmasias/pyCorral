"""Lo propio de Vibe: qué recibe, qué se le apaga y cuándo no se ejecuta."""
import pytest

from conftest import answer_text


@pytest.fixture
def agent():
    return "vibe"


def test_recibe_el_encargo_sin_interaccion(corral):
    prompt = "echo hecho # \"comillas\" $HOME `pwd` ñ\nsegunda=línea"
    assert answer_text(corral.run(prompt)).strip() == "hecho"
    args = corral.fake_args()
    assert args[:2] == ["--trust", "--auto-approve"] and "--model" not in args and "--thinking" not in args
    assert "\n".join(corral.fake_args()).endswith(f"--prompt={prompt}")


def test_un_encargo_que_empieza_por_guion_no_es_una_opcion(corral):
    corral.run("--version")
    assert corral.fake_args()[-1] == "--prompt=--version"


def test_modelo_y_esfuerzo(corral, monkeypatch):
    monkeypatch.setenv("CORRAL_VIBE_MODEL", "mistral-medium")
    monkeypatch.setenv("CORRAL_VIBE_VARIANT", "low")
    corral.restart()
    answer_text(corral.run("echo hecho", variant="high"))
    args = corral.fake_args()
    assert args[args.index("--model") + 1] == "mistral-medium"
    assert args[args.index("--thinking") + 1] == "high"


def test_conectores_apagados_aunque_el_usuario_los_active(corral, monkeypatch):
    """Los de la cuenta de Mistral dan acceso a servicios personales."""
    monkeypatch.setenv("VIBE_ENABLE_CONNECTORS", "true")
    monkeypatch.setenv("CORRAL_VIBE_ENV", "VIBE_ENABLE_CONNECTORS:CORRAL_TEST")
    answer_text(corral.run("echo hecho"))
    env = corral.fake_env()
    for name in ("CONNECTORS", "MCP", "TELEMETRY", "UPDATE_CHECKS"):
        assert env[f"VIBE_ENABLE_{name}"] == "false"


def test_recibe_el_contrato_y_no_la_configuracion_personal(corral):
    personal = corral.home / ".vibe"
    personal.mkdir()
    for name in ("AGENTS.md", "config.toml", "vibehistory"):
        (personal / name).write_text("personal")
    answer = answer_text(corral.run("cat ~/.vibe/AGENTS.md; echo; ls -A ~/.vibe; echo x >> ~/.vibe/AGENTS.md || echo no"))
    assert answer.startswith("# Contrato del becario")
    assert sorted(answer.split()[-3:]) == [".env", "AGENTS.md", "no"]


def test_git_commit_y_push_rechazados(corral):
    setup = "git init -q . && git init -q --bare d.git && git config user.name x && git config user.email x@x"
    orders = "git commit -q --allow-empty -m x; echo $?; git commit -q --no-verify --allow-empty -m x; git push -q ./d.git HEAD:main; echo $?"
    answer = answer_text(corral.run(f"{setup}; {orders}; git -C d.git branch | wc -l"))
    assert answer.split() == ["1", "1", "0"]


def test_sin_clave_no_se_ejecuta_y_dice_donde_va(corral):
    (corral.home / ".config/corral/vibe.env").unlink()
    answer = corral.run("echo hola > prueba")
    assert answer.startswith("error: rc=1") and ".config/corral/vibe.env" in answer
    assert not (corral.workdir / "prueba").exists()


def test_fuera_de_un_entorno_propio_no_se_ejecuta(corral):
    """Habría que enseñarle la carpeta entera donde esté, y en ~/.local hay credenciales."""
    (corral.tmp_path / "vibe-venv/pyvenv.cfg").unlink()
    assert "entorno propio" in corral.run("echo hola")


def test_fuera_de_linux_no_se_ejecuta(corral):
    uname = corral.tmp_path / "node/bin/uname"
    uname.write_text("#!/bin/sh\necho Darwin\n")
    uname.chmod(0o755)
    assert "solo está disponible en Linux" in corral.run("echo hola")


@pytest.mark.parametrize("code, reason", [("2", "falló el modelo"), ("3", "se detuvo sin terminar"), ("4", "abortó")])
def test_explica_el_codigo_de_salida(corral, code, reason):
    answer = corral.run(f"exit {code}")
    assert answer.startswith(f"error: rc={code}, ") and reason in answer
