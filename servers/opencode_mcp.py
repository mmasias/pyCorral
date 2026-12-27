import glob
import os
import shutil

from base import BaseAgentMCP, run


def _find_opencode() -> str:
    opencode_bin = shutil.which("opencode")
    if opencode_bin:
        return opencode_bin
    candidates = sorted(
        glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/opencode")),
        reverse=True,
    )
    if candidates:
        return candidates[0]
    raise RuntimeError(
        "No se encontro el binario 'opencode'. Instala OpenCode o verifica PATH."
    )


OPENCODE_BIN = _find_opencode()
DEFAULT_VARIANT = os.environ.get("CORRAL_OPENCODE_VARIANT") or "low"
WRAPPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "opencode-wrapper.sh")


def _make_env() -> dict:
    node_bin = os.path.dirname(OPENCODE_BIN)
    current_path = os.environ.get("PATH", "")
    return {
        **os.environ,
        "PATH": f"{node_bin}:{current_path}",
        "HOME": os.path.expanduser("~"),
    }


class OpenCodeMCP(BaseAgentMCP):
    def __init__(self):
        super().__init__("opencode", "opencode-mcp", os.path.expanduser("~/misRepos/corral/opencode"))

    def _extra_schema_props(self) -> dict:
        return {
            "variant": {
                "type": "string",
                "description": (
                    "Esfuerzo de razonamiento del modelo. En GLM: low, high o max. "
                    f"Por defecto {DEFAULT_VARIANT}; subirlo solo si la tarea lo pide "
                    "(diseño, revisión difícil), porque puede tardar varios minutos."
                ),
            }
        }

    def _extra_args(self, arguments: dict) -> dict:
        return {"variant": arguments.get("variant") or DEFAULT_VARIANT}

    def _command(self, prompt_file: str, **kwargs) -> list:
        return [WRAPPER, prompt_file, kwargs["variant"]]

    def _env(self) -> dict:
        return _make_env()


if __name__ == "__main__":
    run(OpenCodeMCP())
