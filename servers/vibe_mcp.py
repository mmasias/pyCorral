import os

from base import BaseAgentMCP, run

WRAPPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "vibe-wrapper.sh")


class VibeMCP(BaseAgentMCP):
    default_variant = os.environ.get("CORRAL_VIBE_VARIANT") or ""
    variant_help = (
        "Esfuerzo de razonamiento del modelo: low, medium, high o max, según el modelo. "
        "Sin indicarlo, el que traiga el modelo."
    )
    exit_reasons = {
        "2": "falló el modelo o el propio Vibe",
        "3": "Vibe se detuvo sin terminar: límite del modelo, o se negó a responder",
        "4": "Vibe abortó el encargo",
    }

    def __init__(self):
        super().__init__("vibe", "vibe-mcp", os.path.expanduser("~/misRepos/corral/vibe"))

    def _command(self, prompt_file: str, variant: str) -> list:
        return [WRAPPER, prompt_file, variant]


if __name__ == "__main__":
    run(VibeMCP())
