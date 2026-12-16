# Import standard packages
import json
from pathlib import Path
from typing import Any

# Each router's dataset lives in its own subdirectory, e.g. evals/router/jev/dataset.json
EVALS_DIR = Path(__file__).parent


def load_dataset(name: str) -> list[dict[str, Any]]:
    """
    Load a router's dataset.

    Args:
        name (str): The router whose dataset to load, e.g. "jev"

    Returns:
        list[dict[str, Any]]: The dataset entries
    """
    return json.loads((EVALS_DIR / name / "dataset.json").read_text())


def save_dataset(name: str, dataset: list[dict[str, Any]]) -> None:
    """
    Write a router's dataset back to disk, via a temp file so a crash mid-write can't corrupt it.

    Args:
        name (str): The router whose dataset to write, e.g. "jev"
        dataset (list[dict[str, Any]]): The dataset entries to write
    """
    path = EVALS_DIR / name / "dataset.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(dataset, indent=2) + "\n")
    tmp.replace(path)
