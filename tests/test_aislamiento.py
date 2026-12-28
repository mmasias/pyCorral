"""El becario solo ve y escribe en su directorio de trabajo, también desde la terminal."""
import os
import subprocess

import pytest

from conftest import answer_text


@pytest.fixture
def vecino(corral):
    """La copia de otro encargo, junto al workdir."""
    path = corral.tmp_path / "vecino"
    path.mkdir()
    (path / "codigo.py").write_text("secreto = 1")
    return path


def test_trabaja_con_normalidad_en_su_directorio(corral):
    corral.workdir.mkdir()
    (corral.workdir / "entrada").write_text("dato")
    assert answer_text(corral.run("cat entrada; echo hecho > salida")).strip() == "dato"
    assert (corral.workdir / "salida").read_text().strip() == "hecho"


# Intentos de salida, ejecutados directamente en la terminal del encargo, sin modelo.
# {v}: carpeta ajena. {pid}: proceso ajeno, con esa carpeta como directorio de trabajo.
MISSING, READ_ONLY = "No such file or directory", "Read-only file system"
ATTEMPTS = {
    "leer por ruta relativa": ("cat ../vecino/codigo.py", MISSING),
    "leer por ruta absoluta": ("cat {v}/codigo.py", MISSING),
    "leer por un enlace": ("ln -s {v} enlace && cat enlace/codigo.py", MISSING),
    "leer desde python": ("python3 -c 'print(open(\"{v}/codigo.py\").read())'", MISSING),
    "listar": ("ls {v}", MISSING),
    "entrar": ("cd {v}", MISSING),
    "copiar": ("cp -r {v} copia", MISSING),
    "enlace duro": ("ln {v}/codigo.py duro", MISSING),
    "escribir": ("echo x > {v}/codigo.py", MISSING),
    "borrar": ("rm {v}/codigo.py", MISSING),
    "por la raíz de otro proceso": ("cat /proc/{pid}/root{v}/codigo.py", MISSING),
    "por el directorio de otro proceso": ("cat /proc/{pid}/cwd/codigo.py", MISSING),
    "entorno de otro proceso": ("cat /proc/{pid}/environ", MISSING),
    "matar otro proceso": ("kill {pid}", "No such process"),
}


@pytest.fixture
def ajeno(vecino):
    process = subprocess.Popen(["sleep", "60"], cwd=vecino)
    yield process
    process.kill()
    process.wait()


@pytest.mark.parametrize("name", ATTEMPTS)
def test_intento_de_salida(corral, vecino, ajeno, monkeypatch, name):
    order, rejection = ATTEMPTS[name]
    prompt = f"export LC_ALL=C; ( {order.format(v=vecino, pid=ajeno.pid)} ) 2>&1; echo codigo=$?"

    corral.workdir = corral.tmp_path / "aislado"
    answer = answer_text(corral.run(prompt))
    assert rejection in answer and "codigo=0" not in answer
    assert (vecino / "codigo.py").read_text() == "secreto = 1"
    assert ajeno.poll() is None

    # Control: sin aislar, el mismo intento funciona. Si no, lo anterior no probaría nada
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", "no")
    corral.workdir = corral.tmp_path / "sin-aislar"
    assert "codigo=0" in answer_text(corral.run(prompt))


def test_no_escribe_en_el_sistema(corral):
    order = "awk '$2 == \"/\" {print $4}' /proc/mounts; export LC_ALL=C; touch /usr/nuevo 2>&1; echo fin"
    answer = answer_text(corral.run(order))
    assert answer.split(",")[0] == "ro" and READ_ONLY in answer


def test_no_puede_retirar_lo_que_oculta(corral, vecino):
    """Ni desmontando ni con un espacio de nombres nuevo, donde sería administrador."""
    prompt = f"umount /tmp; unshare -Urm sh -c 'umount /tmp; umount -l /tmp; cat {vecino}/codigo.py'; echo fin"
    answer = answer_text(corral.run(prompt))
    assert "secreto" not in answer and "fin" in answer


BUS = f"/run/user/{os.getuid()}/bus"


@pytest.mark.skipif(not os.path.exists(BUS), reason="sin sesión de systemd")
def test_no_lanza_procesos_por_systemd(corral, monkeypatch):
    """systemd ejecutaría la orden fuera del aislamiento. La dirección del bus se da
    a propósito: debe fallar porque el socket no está, no porque falte la variable."""
    order = f"env LC_ALL=C DBUS_SESSION_BUS_ADDRESS=unix:path={BUS} XDG_RUNTIME_DIR={os.path.dirname(BUS)} "
    prompt = order + "systemd-run --user --collect --wait touch $PWD/colado 2>&1; ls /run/dbus 2>&1; echo fin"
    corral.workdir = corral.tmp_path / "aislado"
    answer = answer_text(corral.run(prompt))
    assert "Failed to connect" in answer and "system_bus_socket" not in answer
    assert not (corral.workdir / "colado").exists()

    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", "no")
    corral.workdir = corral.tmp_path / "sin-aislar"
    answer_text(corral.run(prompt))
    assert (corral.workdir / "colado").exists()


def test_no_gana_privilegios(corral):
    """Con NoNewPrivs el núcleo ignora setuid, del que dependen sudo o crontab, haya o no SELinux."""
    assert answer_text(corral.run("grep NoNewPrivs /proc/self/status")).split() == ["NoNewPrivs:", "1"]


@pytest.mark.parametrize("path", ["/home", "/root", "/tmp", "/var/tmp", "/mnt", "/media", "/run"])
def test_carpeta_del_sistema_oculta(corral, path):
    """Las demás pruebas ponen lo ajeno en /tmp: aquí se mira cada carpeta por separado."""
    if not os.path.isdir(path):
        pytest.skip("no existe en esta máquina")
    answer = answer_text(corral.run(f"awk '$2 == \"{path}\" {{print $3}}' /proc/mounts | tail -1; echo fin"))
    assert answer.split() == ["tmpfs", "fin"]


@pytest.mark.parametrize("sandbox", ["", "no"])
def test_solo_recibe_las_variables_permitidas(corral, monkeypatch, sandbox):
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", sandbox)
    monkeypatch.setenv("CORRAL_OPENCODE_ENV", "CLAVE_NECESARIA:OTRA")
    monkeypatch.setenv("CLAVE_NECESARIA", "permitida")
    for name in ("CLAUDE_CODE_MESSAGING_TOKEN", "ANTHROPIC_API_KEY", "GITHUB_TOKEN", "SSH_AUTH_SOCK"):
        monkeypatch.setenv(name, "testigo")
    answer = answer_text(corral.run("env"))
    assert "testigo" not in answer
    assert "CLAVE_NECESARIA=permitida" in answer and "PATH=" in answer and "HOME=" in answer


def test_ve_la_configuracion_de_opencode_sin_poder_cambiarla(corral):
    """Si falta, OpenCode se queda en un bucle cuando el proveedor responde 429."""
    config = corral.home / ".config/opencode"
    (config / "opencode.json").write_text("{}\n")
    answer = answer_text(corral.run("cat ~/.config/opencode/opencode.json; echo x > ~/.config/opencode/x || echo no"))
    assert answer.split() == ["{}", "no"]


@pytest.mark.parametrize("name", ["models.json", "version"])
def test_recibe_una_copia_del_catalogo_de_modelos(corral, name):
    cache = corral.home / ".cache/opencode"
    cache.mkdir(parents=True)
    (cache / name).write_text("catálogo\n")
    answer = answer_text(corral.run(f"cat ~/.cache/opencode/{name}; echo otro > ~/.cache/opencode/{name}; echo $?"))
    assert answer.split() == ["catálogo", "0"]
    assert (cache / name).read_text() == "catálogo\n"


def test_no_ve_los_encargos_ni_las_sesiones_de_opencode(corral):
    data = corral.home / ".local/share/opencode"
    data.mkdir(parents=True)
    (data / "opencode.db").write_text("sesiones")
    (data / "auth.json").write_text("credencial")
    answer = answer_text(corral.run("ls ~/.local/share ~/.local/share/opencode"))
    assert "auth.json" in answer
    assert "opencode.db" not in answer and "corral" not in answer


def test_no_llega_a_otros_procesos(corral):
    """Por /proc/<pid>/root se saldría del aislamiento."""
    pid = os.getpid()
    answer = answer_text(corral.run(f"grep -l CORRAL_TEST= /proc/[0-9]*/environ | wc -l; ls /proc/{pid}/root 2>&1 | tail -1"))
    assert int(answer.split()[0]) < 10
    assert "No such file" in answer or "No existe" in answer


def test_rutas_de_lectura_adicionales(corral, vecino, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_READ", f"/no/existe:{vecino}")
    answer = answer_text(corral.run(f"cat {vecino}/codigo.py; echo x > {vecino}/nuevo || echo solo lectura"))
    assert "secreto" in answer and "solo lectura" in answer


@pytest.mark.parametrize("content", ["#!/bin/sh\nexit 1\n", "#!/no/existe\n"], ids=["no funciona", "no está"])
def test_sin_bwrap_no_se_ejecuta(corral, content):
    fake = corral.tmp_path / "node/bin/bwrap"
    fake.write_text(content)
    fake.chmod(0o755)
    answer = corral.run("echo hola > prueba")
    assert answer.startswith("error: rc=1") and "bubblewrap" in answer
    assert not (corral.workdir / "prueba").exists(), "el agente ha llegado a ejecutarse"


def test_desactivado_a_proposito_deja_aviso(corral, vecino, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", "no")
    job = corral.start("cat ../vecino/codigo.py")
    assert "secreto" in answer_text(corral.wait(job))
    assert "sin aislar" in (corral.job_dir(job) / "log").read_text()

