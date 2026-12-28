# CORRAL – Orquestador multi-agente para Claude Code

<div align=right>
<sub><b>CORRAL: </b>Composable Orchestration Runtime, Agnostic to Labor<br>Capa de Orquestación para el Reparto de Recursos, Agnóstica a la Labor</sub>
</div>

[![Python 3](https://img.shields.io/badge/Python-3.x-blue.svg)]()
[![MCP](https://img.shields.io/badge/MCP-servers-green.svg)]()

<img src="images/corral.png" width=30% align=right>

## Visión rápida

CORRAL convierte otros agentes de terminal en herramientas MCP que Claude Code
puede usar como `bash` o `Read`. Hoy admite dos, juntos o por separado: **OpenCode**,
que da acceso a modelos de muchos proveedores, y **Mistral Vibe**, solo en Linux:

- Claude Code actúa como **orquestador** (planifica, decide, ensambla).
- Los agentes subordinados se limitan a **ejecutar subtareas** y escribir ficheros.
- Los resultados se intercambian vía **sistema de ficheros**, no por texto volátil.

Casos de uso típicos:

- Arbitraje de costes: delegar tareas baratas/rápidas a modelos pequeños.
- Paralelizar subtareas independientes (varios agentes en paralelo).
- Mantener control total sobre datos y costes (frente a SaaS de orquestación).

## Arquitectura

El sistema opera bajo una separación de responsabilidades clara:

| Control Plane              | Data Plane                                  |
|---|---|
| **Claude Code**           | **OpenCode, Vibe**                          |
| Decide, planifica, delega y ensambla. Es la unidad de razonamiento. | Ejecutan subproblemas acotados, producen artefactos y terminan sin estado persistente. No saben que están siendo orquestados. |

![Piezas de CORRAL](images/modelosUML/arquitectura.svg)

Un encargo, de principio a fin:

![Secuencia de un encargo](images/modelosUML/encargo.svg)

Las fuentes están en `modelosUML/`; para regenerar las imágenes, `plantuml -tsvg -o ../images/modelosUML modelosUML/*.puml`.

## Instalación

### Requisitos

- Claude Code
- OpenCode (`npm install -g opencode-ai`), Vibe (`uv tool install mistral-vibe`) o los dos
- En Linux, `bubblewrap`
- Python 3.10 o posterior con `venv` (en Debian y Ubuntu: `sudo apt install python3-venv`)

### Instalar o actualizar

```bash
git clone https://github.com/mmasias/pyCorral
cd pyCorral
./setup.sh
```

`setup.sh` copia los servidores en `~/mcp-servers`, crea ahí un entorno Python propio con las dependencias de `requirements.txt`, registra en Claude Code los agentes que encuentre y comprueba que el modelo de OpenCode sigue disponible. Se puede repetir: para actualizar, `git pull` y volver a ejecutarlo. Si un fichero desplegado difería, guarda una copia. Después hay que reiniciar Claude Code.

### Elegir modelo

Sin configurar nada se usa un modelo gratuito de OpenCode. Para usar otro:

```bash
opencode models                        # modelos disponibles
opencode auth login                    # si el proveedor lo requiere
claude mcp remove opencode -s user     # solo si ya estaba registrado
CORRAL_OPENCODE_MODEL="proveedor/modelo" ./setup.sh
```

Los proveedores retiran modelos sin aviso. Si los encargos empiezan a fallar, repetir `./setup.sh`: avisa si el modelo ya no figura.

### Añadir Vibe

Vibe solo funciona en Linux y necesita una clave de API de Mistral propia, en `~/.config/corral/vibe.env`. Cómo guardarla y en qué se diferencia de OpenCode: [Vibe](docs/vibe.md).

### Esfuerzo de razonamiento

Los encargos aceptan `variant`, el esfuerzo de razonamiento del modelo. En OpenCode es `low` por defecto, que se puede cambiar con la variable `CORRAL_OPENCODE_VARIANT`; en Vibe, el que traiga el modelo, o el de `CORRAL_VIBE_VARIANT`. Subirlo (`high`, `max`) tiene sentido en diseño o revisiones difíciles, a cambio de esperas de varios minutos. Los niveles dependen del modelo: en OpenCode, `opencode models <proveedor> --verbose` los muestra en `variants`.

### Contrato del becario

OpenCode y Vibe trabajan con las normas de `servers/opencode-config/AGENTS.md` más las del `AGENTS.md` y el `CLAUDE.md` del repo donde se ejecute. No cargan `~/.claude/CLAUDE.md`: muchas de esas normas suponen que hay una persona delante. Lo específico de un encargo va en su prompt.

`opencode.json`, en la misma carpeta, carga el `CLAUDE.md` del repo y deniega `git commit` y `git push`. En Vibe los rechazan los hooks de `servers/git-hooks`, que sustituyen a los del repo durante el encargo. Es una red contra descuidos, no una barrera de seguridad: las dos se pueden esquivar.

Los cambios se hacen en el repo y se despliegan con `./setup.sh`.

### Aislamiento del becario

En Linux, cada encargo se ejecuta dentro de `bwrap` y solo ve lo que se le nombra. Lo impone el sistema, no una instrucción. En macOS no hay aislamiento.

![Qué ve un agente aislado](images/modelosUML/aislamiento.svg)

Dos consecuencias prácticas:

- El `workdir` tiene que contener todo lo que el encargo necesite: si es un repo, su raíz.
- Las herramientas de `/opt` o de la carpeta personal se añaden con `CORRAL_OPENCODE_READ`.

El resto de consecuencias, las variables que lo ajustan y los límites conocidos: [Aislamiento](docs/aislamiento.md).

### Permisos

Para que Claude Code delegue sin pedir confirmación, en `~/.claude/settings.json`:

```json
{
  "permissions": {
    "allow": ["mcp__opencode__*", "mcp__vibe__*"]
  }
}
```

### Probar

En una sesión de Claude Code, pedir un `opencode_run` con:

- `prompt`: `Crea un fichero llamado hola.txt con el texto "hola mundo"`
- `workdir`: `~/misRepos/corral/opencode`

Si aparece `~/misRepos/corral/opencode/hola.txt`, CORRAL funciona.

## ¿Por qué?

En un entorno habitual de trabajo con LLMs, un usuario tiene ya instalados varios clientes CLI: Claude Code, OpenCode u otros. Cada uno tiene sus puntos fuertes, sus modelos y sus costes. El problema es que operan en silos: no hay forma nativa de que uno invoque a otro.

Claude Code ya tiene el bucle de control, el acceso al filesystem y el criterio de parada. Lo que no tiene es capacidad para delegar subproblemas a otros modelos con perspectivas distintas. CORRAL resuelve eso exponiendo cada CLI externo como herramienta MCP: Claude Code llama a `opencode_run` igual que llama a `bash`.

El problema no es solo técnico. Los modelos LLM tienen costes de razonamiento distintos: mantener a Claude concentrado en la coordinación y el criterio de calidad, mientras tareas de generación simple (borradores, análisis, ficheros) se delegan a modelos más rápidos y baratos, es una decisión de diseño que afecta tanto al coste como al resultado final.

Las plataformas SaaS de orquestación ofrecen esta capacidad, pero a cambio de pérdida de control, dependencia de proveedor y envío de datos a intermediarios. Este sistema resuelve el mismo problema desde la infraestructura propia.

## ¿Qué?

### El contrato mínimo

CORRAL no está acoplado a LLMs. El contrato que debe cumplir cualquier worker es ejecutarse de forma no interactiva, recibir instrucciones (vía argumentos o ficheros) y escribir resultados en un directorio de trabajo. Lo que haya dentro del proceso es irrelevante para el orquestador.

Hoy los workers son LLMs invocados desde CLI. Mañana pueden ser un renderizador de diagramas (PlantUML, Graphviz), un verificador formal (TLC, Alloy), un sintetizador de audio (Csound) o un transcodificador multimedia (ffmpeg).

La diferencia entre CORRAL y un coordinador de procesos estático (Make, Snakemake, Airflow) no es que los workers sean LLMs. Es que el coordinador —Claude— razona en tiempo de ejecución: decide qué delegar, a quién y cuándo recoger, en función del estado real del proyecto, sin un DAG declarado de antemano.

### El sistema de ficheros como bus de datos

- El output de cada agente son ficheros escritos en un directorio de trabajo (workdir).
- El orquestador inspecciona los resultados con sus propias herramientas (Read, Glob, Grep).

Esto elimina la dependencia de flujos de texto volátiles y permite verificación determinista sobre el artefacto final.

### Modos de invocación

Con Vibe son los mismos, con el prefijo `vibe_`. Cada agente solo consulta y cancela sus propios encargos.

| Herramienta | Modo | Comportamiento |
|---|---|---|
| `opencode_run` | Síncrono | Bloquea hasta terminar, con un máximo de 5 minutos |
| `opencode_run_async` | Asíncrono | Devuelve `job_id` inmediatamente |
| `opencode_done` | Consulta | Devuelve "pendiente", "listo: `<ruta>`", "cancelado" o "error: ..." |
| `opencode_cancel` | Cancelación | Detiene el encargo y todos los procesos que haya lanzado |

Un encargo asíncrono se detiene solo a los 15 minutos (`CORRAL_MAX_MINUTES`). Sigue en marcha aunque se cierre Claude Code, y se puede consultar o cancelar desde cualquier sesión.

Cada encargo tiene su carpeta, separada del workdir:

```
~/.local/share/corral/jobs/<job_id>/
├── encargo.md    prompt recibido
├── estado.json   agente, workdir, proceso, inicio
├── output.md     lo que imprime el agente: es la ruta que devuelve "listo"
├── log           salida de error
└── resultado     código de salida, "tiempo" o "cancelado"
```

En el workdir solo aparecen los ficheros que el encargo pida crear. Las carpetas de encargos terminados se borran a los 7 días de su última actividad, al arrancar el servidor. Los tokens se imputan al proveedor del modelo elegido.

### Limitaciones actuales

| Limitación            | Descripción                                                                                 |
|---|---|
| Sin retry automático  | Si un agente falla a mitad de tarea, no hay rollback ni reintento.                         |
| Sin observabilidad    | No hay logs estructurados del ciclo de vida de cada job.                                    |
| Cancelación en macOS | Un proceso que haya perdido a su padre puede sobrevivir a la cancelación. En Linux también se detiene. |
| **Aislamiento solo en Linux** | En macOS, los límites son normas para el agente, no un aislamiento del sistema. Ver [Aislamiento](docs/aislamiento.md) |

## ¿Para qué?

### Arbitraje de costes y segunda opinión

- **Coste:** el volumen (borradores, código repetitivo, investigación de muchos pasos) va a un modelo más barato; Claude conserva la decisión y la verificación.
- **Independencia:** quien escribe y quien revisa son modelos de proveedores distintos.

### Paralelismo real

El modo async permite lanzar varios encargos a la vez sobre subtareas independientes. El tiempo total se aproxima al del más lento, no a la suma de todos.

```python
job_a = opencode_run_async(prompt="...", workdir="~/misRepos/corral/tasks/web/a")
job_b = opencode_run_async(prompt="...", workdir="~/misRepos/corral/tasks/web/b")
# seguir con otra cosa, sin consultar continuamente
opencode_done(job_a)
opencode_done(job_b)
# revisar y ensamblar
```

Un workdir por encargo simultáneo, para que los agentes no se pisen los ficheros que crean.

### Extensibilidad sin dependencia de proveedor

El patrón "agente como herramienta" permite añadir cualquier CLI con modo no-interactivo sin modificar el orquestador.

Frente a plataformas SaaS: la ventaja es control total. La contrapartida es real: las plataformas cerradas incluyen observabilidad, retry logic y gestión de estado que aquí son responsabilidad del operador.

### Frente a las alternativas

<div align=center>

| Alternativa | Sí | Pero | Y entonces CORRAL… |
|---|---|---|---|
| **[LangChain](https://www.langchain.com/)** | Muy madura, gran ecosistema | Abstracción excesiva, difícil de depurar, tus datos pasan por su stack | CORRAL es transparente: cada llamada es un proceso que puedes inspeccionar, matar o redirigir desde el terminal |
| **[LlamaIndex](https://www.llamaindex.ai/)** | Excelente para RAG y contexto documental | No es orquestación multi-agente real | CORRAL orquesta agentes heterogéneos con modelos y proveedores distintos, no documentos |
| **[CrewAI](https://www.crewai.com/)** | Multi-agente con roles, fácil de arrancar | Los agentes no son CLIs reales, todo ocurre dentro del mismo proceso Python | CORRAL usa CLIs reales con sus propios modelos y costes imputados a sus proveedores, no a uno solo |
| **[AutoGen](https://microsoft.github.io/autogen/)** | Conversación entre agentes sofisticada | Complejo, opinionado, difícil de controlar el flujo | CORRAL delega el criterio al orquestador (Claude Code), no a un framework |
| **[n8n](https://n8n.io/) / [Make](https://www.make.com/)** | Visual, rápido para flujos simples | Ejecuta recetas fijas, sin razonamiento | CORRAL no ejecuta un flujo predefinido: Claude Code decide en tiempo real qué delegar, a quién y cuándo recoger |
| **[Dify](https://dify.ai/) / [Flowise](https://flowiseai.com/)** | GUI, cero código | Tus datos en servidores ajenos, sin control real | CORRAL corre en tu máquina, tus tokens van directo a cada proveedor, sin intermediarios |
| **[Make](https://www.gnu.org/software/make/) / [Snakemake](https://snakemake.github.io/) / [Airflow](https://airflow.apache.org/)** | Coordinan procesos arbitrarios, no solo LLMs | El grafo de tareas está declarado de antemano; el coordinador no razona | En CORRAL el coordinador es Claude: decide en tiempo real qué delegar, a quién y cuándo recoger, en función del estado real del proyecto |

</div>

## Tests

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

Prueban el servidor y el wrapper reales con un `opencode` y un `vibe` falsos, sin red ni modelo, en torno a medio minuto. Las de aislamiento se ejecutan una vez por agente. Un fallo conocido se marca `xfail` con su issue: al corregirlo, la suite avisa para que se quite la marca. Necesitan Linux, porque comprueban los procesos en `/proc`.

## Diagnóstico de problemas frecuentes

### `Failed to connect` en `claude mcp list`

```bash
~/mcp-servers/.venv/bin/python ~/mcp-servers/opencode_mcp.py
```

Si se queda esperando, el servidor arranca bien. Si muestra un error, repetir `./setup.sh`.

### El encargo falla o no crea ficheros

Probar el wrapper sin CORRAL de por medio:

```bash
mkdir -p /tmp/oc_test && cd /tmp/oc_test
echo "Crea resultado.txt con 'prueba ok'" > /tmp/prompt.txt
~/mcp-servers/opencode-wrapper.sh /tmp/prompt.txt
```

Causas habituales: el modelo ya no existe (`opencode models`) o falta autenticación (`opencode auth login`). Con Vibe, lo mismo con `vibe-wrapper.sh`; si el error dice que la clave no es válida, volver a [guardarla](docs/vibe.md#guardar-la-clave).

### Cambié el modelo y sigue usando el anterior

El servidor MCP lee el entorno una sola vez, al arrancar. Hay que reiniciar Claude Code. Si el modelo se fijó al registrar el servidor, ese valor prevalece sobre `~/.bashrc`: volver a registrarlo.

### OpenCode no puede leer otro directorio

Es lo previsto: el encargo está aislado y solo ve su workdir. Si necesita un repo, el workdir debe ser la raíz de ese repo. Para herramientas de fuera, `CORRAL_OPENCODE_READ`. Ver [Aislamiento](docs/aislamiento.md).

### `error: job no encontrado`

El `job_id` está mal escrito, o el encargo terminó hace más de 7 días y se ha borrado. Reiniciar el servidor o abrir otra sesión no pierde encargos.

## Desarrollar con CORRAL

[Guía del gallo](docs/guia-del-gallo.md): cómo prepara, encarga, revisa e integra el agente que orquesta. Se apoya en miRUP como método.

## Experimentos

- [Prueba 001 — Evaluación del nombre CORRAL](docs/prueba001.md)

## Extensiones y ecosistema

### Incorporar nuevos workers

Cualquier ejecutable con modo no interactivo puede convertirse en herramienta del corral — no solo LLMs. Los pasos son los mismos independientemente de lo que haya dentro del proceso:

- **Paso 1**: verificar modo no-interactivo (`--batch`, `-y`, argumentos directos — sin prompts de teclado)
- **Paso 2**: verificar que el proceso escribe resultados en el directorio de trabajo actual
- **Paso 3**: usar `vibe_mcp.py` y `vibe-wrapper.sh` como plantilla: el primero hereda de `BaseAgentMCP`, el segundo declara qué necesita ver el agente
- **Paso 4**: añadirlo a las pruebas de aislamiento, incluida la de no ver las credenciales de los demás
- **Paso 5**: registrar con `claude mcp add` y añadir el permiso en `settings.json`

### Modelos locales

No hay hoy ningún worker local, pero se prevé incorporarlo cuando haya un modelo con tiempos razonables. La vía preferente es configurarlo como proveedor de OpenCode y elegirlo con `CORRAL_OPENCODE_MODEL`: así hereda sus herramientas y permisos, sin un servidor propio.

Hasta diciembre de 2026 hubo servidores para Gemini, Kiro y Ollama (`ollama`, `qwen` y `gemma`). Siguen en el historial de git, en el commit `4e64fe5`. En una instalación anterior, `./setup.sh` indica cómo retirarlos.

### CORRAL + myClaudeContext

CORRAL funciona de forma autónoma, pero combinado con [myClaudeContext](https://github.com/mmasias/myClaudeContext-template) la ecuación se completa: myClaudeContext aporta memoria persistente y contexto sincronizado entre máquinas; CORRAL aporta la invocación en tiempo real de agentes subordinados.

Las normas que recibe el becario se describen en [Contrato del becario](#contrato-del-becario). El `workdir` que CORRAL le pasa determina qué normas de proyecto recibe: solo las que están dentro de él.

## About

Claude: Orquestador de Recursos Remotos para Agentes en Loop / Claude Orchestrated Runtime for Remote Agent Loop
