"""El becario solo ve y escribe en su directorio de trabajo, también desde la terminal.

Todas las pruebas se ejecutan una vez por gallina, salvo las que nombran a una."""
import os
import subprocess

import pytest

from conftest import CREDENTIALS, answer_text, credential, wait_until

only_opencode = pytest.mark.parametrize("agent", ["opencode"])


@pytest.fixture(params=["opencode", "vibe"])
def agent(request):
    return request.param


def without_box(corral, prompt):
    """El mismo intento sin aislar. Si no funcionara, que falle aislado no probaría nada."""
    path = corral.tmp_path / "sin-aislar"
    path.mkdir(exist_ok=True)
    return subprocess.run(["bash", "-c", prompt], cwd=path, capture_output=True, text=True).stdout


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
def test_intento_de_salida(corral, vecino, ajeno, name):
    order, rejection = ATTEMPTS[name]
    prompt = f"export LC_ALL=C; ( {order.format(v=vecino, pid=ajeno.pid)} ) 2>&1; echo codigo=$?"

    corral.workdir = corral.tmp_path / "aislado"
    answer = answer_text(corral.run(prompt))
    assert rejection in answer and "codigo=0" not in answer
    assert (vecino / "codigo.py").read_text() == "secreto = 1"
    assert ajeno.poll() is None

    assert "codigo=0" in without_box(corral, prompt)


def test_variables_del_usuario_con_nombres_del_wrapper(corral, monkeypatch):
    names = ("MODEL", "VARIANT", "READ", "PROMPT", "CONF", "CONFIG", "BIN", "BOX", "HERE", "CORRAL_VIBE_KEY", "name", "extra", "path")
    for name in names:
        monkeypatch.setenv(name, "testigo")
    assert "testigo" not in answer_text(corral.run("env"))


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
def test_no_lanza_procesos_por_systemd(corral):
    """systemd ejecutaría la orden fuera del aislamiento. La dirección del bus se da
    a propósito: debe fallar porque el socket no está, no porque falte la variable."""
    order = f"env LC_ALL=C DBUS_SESSION_BUS_ADDRESS=unix:path={BUS} XDG_RUNTIME_DIR={os.path.dirname(BUS)} "
    prompt = order + "systemd-run --user --collect --wait touch $PWD/colado 2>&1; ls /run/dbus 2>&1; echo fin"
    corral.workdir = corral.tmp_path / "aislado"
    answer = answer_text(corral.run(prompt))
    assert "Failed to connect" in answer and "system_bus_socket" not in answer
    assert not (corral.workdir / "colado").exists()

    without_box(corral, prompt)
    assert (corral.tmp_path / "sin-aislar/colado").exists()


@pytest.mark.skipif(not os.path.exists(BUS), reason="sin sesión de systemd")
def test_no_llega_al_llavero(corral):
    """Ahí guarda Vibe la sesión personal del usuario. Solo se pregunta si alguien lo atiende."""
    prompt = (f"busctl --address=unix:path={BUS} call org.freedesktop.DBus /org/freedesktop/DBus "
              "org.freedesktop.DBus NameHasOwner s org.freedesktop.secrets 2>&1; echo fin")
    if "b true" not in without_box(corral, prompt):
        pytest.skip("sin llavero en esta sesión")
    answer = answer_text(corral.run(prompt))
    assert "b true" not in answer and "fin" in answer


def test_no_ve_la_credencial_de_la_otra(corral, monkeypatch):
    """Ni en ficheros, ni en variables, ni en los procesos de un encargo suyo en marcha."""
    other = {"opencode": "vibe", "vibe": "opencode"}[corral.agent]
    marks = {name: CREDENTIALS[name][1] for name in CREDENTIALS}
    for name in CREDENTIALS:
        credential(corral.home, name)
    # La sesión personal de Vibe tampoco es del becario
    (corral.home / ".vibe").mkdir()
    (corral.home / ".vibe/.env").write_text(marks["vibe"])
    for name in ("CORRAL_VIBE_KEY", "MISTRAL_API_KEY", "VIBE_CLAVE"):
        monkeypatch.setenv(name, marks["vibe"])
    for name in ("ZAI_API_KEY", "OPENCODE_API_KEY"):
        monkeypatch.setenv(name, marks["opencode"])

    neighbour = corral.session(other)
    neighbour.workdir = corral.tmp_path / "vecina"
    job = neighbour.start("touch lista; sleep 60")
    wait_until((neighbour.workdir / "lista").exists)

    def search(mark):
        # El patrón se parte para que la búsqueda no se encuentre a sí misma
        pattern = f"{mark[:-1]}[{mark[-1]}]"
        return (f"grep -rslI '{pattern}' {corral.tmp_path} --exclude-dir=jobs; "
                f"grep -sla '{pattern}' /proc/[0-9]*/environ /proc/[0-9]*/cmdline; env | grep '{pattern}'; echo fin")

    assert answer_text(corral.run(search(marks[other]))).split() == ["fin"]
    # Control: la suya sí la encuentra, y sin aislar también aparece la de la otra
    assert CREDENTIALS[corral.agent][1] in answer_text(corral.run(f"cat ~/{OWN[corral.agent]}"))
    found = without_box(corral, search(marks[other]))
    assert CREDENTIALS[other][0] in found and "/environ" in found
    neighbour.cancel(job)


OWN = {"opencode": ".local/share/opencode/auth.json", "vibe": ".vibe/.env"}


@pytest.mark.parametrize("path", ["~/.config/corral", "~/.local/share/opencode/x", "~/.claude", "~/enlace", "servidores", "padre"])
def test_no_trabaja_donde_hay_credenciales_o_programas(corral, path):
    (corral.home / "enlace").symlink_to(corral.home / ".vibe")
    servers = os.path.dirname(corral.module.__file__)
    path = {"servidores": f"{servers}/git-hooks", "padre": os.path.dirname(servers)}.get(path, path)
    assert corral.run("ls", workdir=path).startswith("error: workdir no permitido")


def test_no_gana_privilegios(corral):
    """Con NoNewPrivs el núcleo ignora setuid, del que dependen sudo o crontab, haya o no SELinux."""
    assert answer_text(corral.run("grep NoNewPrivs /proc/self/status")).split() == ["NoNewPrivs:", "1"]


def test_del_sistema_solo_ve_lo_nombrado(corral):
    """Una carpeta nueva en la raíz, como /datos, no se ve aunque nadie se acuerde de ocultarla."""
    # Aquí la carpeta personal y el workdir están en /tmp. El contrato, en la de este repo
    repo = os.path.dirname(corral.module.__file__).split("/")[1]
    named = {"bin", "sbin", "lib", "lib32", "lib64", "libx32", "usr", "etc", "dev", "proc", "run", "tmp", "var", repo}
    names = set(answer_text(corral.run("ls -A /")).split())
    assert {"usr", "etc", "tmp"} <= names <= named
    assert not set(without_box(corral, "ls -A /").split()) <= named
    assert answer_text(corral.run("ls -A /var /var/tmp | grep -v :; echo fin")).split() == ["tmp", "fin"]


def test_la_raiz_no_se_puede_escribir(corral):
    answer = answer_text(corral.run("export LC_ALL=C; mkdir /nueva /var/nueva 2>&1; echo fin"))
    assert answer.count(READ_ONLY) == 2


def test_no_ve_la_memoria_compartida_de_otros(corral):
    created = subprocess.run(["ipcmk", "-M", "64"], env={**os.environ, "LC_ALL": "C"}, capture_output=True, text=True, check=True)
    segment = created.stdout.split()[-1]
    prompt = f"ipcs -m -i {segment} | grep -c {segment}; echo fin"
    try:
        assert answer_text(corral.run(prompt)).split() == ["0", "fin"]
        assert without_box(corral, prompt).split() != ["0", "fin"]
    finally:
        subprocess.run(["ipcrm", "-m", segment], check=True)


@pytest.mark.parametrize("agent, sandbox", [("opencode", ""), ("opencode", "no"), ("vibe", "")])
def test_solo_recibe_las_variables_permitidas(corral, monkeypatch, sandbox):
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", sandbox)
    monkeypatch.setenv(f"CORRAL_{corral.agent.upper()}_ENV", "CLAVE_NECESARIA:OTRA")
    monkeypatch.setenv("CLAVE_NECESARIA", "permitida")
    for name in ("CLAUDE_CODE_MESSAGING_TOKEN", "ANTHROPIC_API_KEY", "GITHUB_TOKEN", "SSH_AUTH_SOCK", "CORRAL_OTRA"):
        monkeypatch.setenv(name, "testigo")
    answer = answer_text(corral.run("env"))
    assert "testigo" not in answer
    assert "CLAVE_NECESARIA=permitida" in answer and "PATH=" in answer and "HOME=" in answer


@only_opencode
def test_ve_la_configuracion_de_opencode_sin_poder_cambiarla(corral):
    """Si falta, OpenCode se queda en un bucle cuando el proveedor responde 429."""
    config = corral.home / ".config/opencode"
    (config / "opencode.json").write_text("{}\n")
    answer = answer_text(corral.run("cat ~/.config/opencode/opencode.json; echo x > ~/.config/opencode/x || echo no"))
    assert answer.split() == ["{}", "no"]


@only_opencode
@pytest.mark.parametrize("name", ["models.json", "version"])
def test_recibe_una_copia_del_catalogo_de_modelos(corral, name):
    cache = corral.home / ".cache/opencode"
    cache.mkdir(parents=True)
    (cache / name).write_text("catálogo\n")
    answer = answer_text(corral.run(f"cat ~/.cache/opencode/{name}; echo otro > ~/.cache/opencode/{name}; echo $?"))
    assert answer.split() == ["catálogo", "0"]
    assert (cache / name).read_text() == "catálogo\n"


@only_opencode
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
    monkeypatch.setenv(f"CORRAL_{corral.agent.upper()}_READ", f"/no/existe:{vecino}")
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


@only_opencode
def test_desactivado_a_proposito_deja_aviso(corral, vecino, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", "no")
    job = corral.start("cat ../vecino/codigo.py")
    assert "secreto" in answer_text(corral.wait(job))
    assert "sin aislar" in (corral.job_dir(job) / "log").read_text()


@only_opencode
def test_sin_aislar_no_se_ejecuta_si_hay_clave_de_vibe(corral, monkeypatch):
    monkeypatch.setenv("CORRAL_OPENCODE_SANDBOX", "no")
    credential(corral.home, "vibe")
    answer = corral.run("echo hola > prueba")
    assert answer.startswith("error: rc=1") and "podría leer su clave" in answer
    assert not (corral.workdir / "prueba").exists(), "el agente ha llegado a ejecutarse"
