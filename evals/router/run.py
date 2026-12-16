# Import standard packages
import argparse
import time
from typing import Any, Callable

# Import custom modules
from evals.router import load_dataset, save_dataset
from src.aloy.agent import Aloy
from src.aloy.utils import jev_route


def route_with_jev() -> Callable[[str], str]:
    """
    Build the Jev router. Calls Jev directly, so a Jev failure is recorded instead of silently
    falling back to Claude Haiku like the router node does.

    Returns:
        Callable[[str], str]: Function mapping a prompt to its route
    """
    return lambda prompt: jev_route(prompt).route


def route_with_claude() -> Callable[[str], str]:
    """
    Build the Claude Haiku router, using the exact same prompts as the router node.

    Returns:
        Callable[[str], str]: Function mapping a prompt to its route
    """
    aloy = Aloy()

    return lambda prompt: aloy.route_with_haiku(prompt).route


ROUTERS: dict[str, Callable[[], Callable[[str], str]]] = {
    "jev": route_with_jev,
    "claude": route_with_claude,
}


def next_iteration(dataset: list[dict[str, Any]]) -> int:
    """
    Pick the iteration number for this run: the first iteration that hasn't been run yet,
    otherwise one past the highest iteration so far.

    Args:
        dataset (list[dict[str, Any]]): The loaded dataset entries

    Returns:
        int: The iteration number to record results under
    """
    iterations = [it for entry in dataset for it in entry["iterations"]]

    pending = [it["iteration"] for it in iterations if it["result"] is None]
    if pending:
        return min(pending)

    return max((it["iteration"] for it in iterations), default=0) + 1


def set_iteration(entry: dict[str, Any], i: int, result: str, latency_ms: float) -> None:
    """
    Record this run's result on the entry, filling iteration i if it exists or appending it otherwise.
    The auto judge and reviewer fields are left empty for the later judging and review steps.

    Args:
        entry (dict[str, Any]): The dataset entry to update
        i (int): The iteration number
        result (str): The route the router picked, or "error: ..." if it failed
        latency_ms (float): How long the routing call took, in milliseconds
    """
    for iteration in entry["iterations"]:
        if iteration["iteration"] == i:
            iteration["result"] = result
            iteration["latency_ms"] = latency_ms
            return

    entry["iterations"].append(
        {
            "iteration": i,
            "result": result,
            "latency_ms": latency_ms,
            "auto_judge": None,
            "reviewer": {"result": None, "agreement": None, "comments": None},
        }
    )


def run(name: str) -> int:
    """
    Run every prompt in a router's dataset once and record the results as a new iteration.

    Args:
        name (str): The router to evaluate, one of ROUTERS

    Returns:
        int: The iteration number the results were recorded under
    """
    dataset = load_dataset(name)

    route = ROUTERS[name]()
    i = next_iteration(dataset)
    print(f"\n=== {name} | iteration {i} | {len(dataset)} prompts")

    for entry in dataset:
        # Never retry, a retry would hide failures and Jev calls are paid
        start = time.perf_counter()
        try:
            result = route(entry["prompt"])
        except Exception as e:
            result = f"error: {e}"
        latency_ms = round((time.perf_counter() - start) * 1000, 1)

        set_iteration(entry, i, result, latency_ms)

        # Save after every entry so a crash keeps the calls already made
        save_dataset(name, dataset)

        mark = "ok  " if result == entry["expected_result"] else "MISS"
        print(f"{mark} {entry['id']} {result:<12} {latency_ms:>8.1f} ms  {entry['prompt']!r}")

    return i


def main():
    """
    Run the routers only, e.g. `uv run python -m evals.router.run --router jev`.
    """
    parser = argparse.ArgumentParser(description="Run the routing eval datasets against Jev and/or Claude Haiku.")
    parser.add_argument("--router", choices=[*ROUTERS, "all"], default="all")
    args = parser.parse_args()

    for name in ROUTERS if args.router == "all" else [args.router]:
        run(name)

    return


if __name__ == "__main__":
    main()
