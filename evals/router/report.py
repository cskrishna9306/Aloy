# Import standard packages
import statistics
from typing import Any, get_args

# Import custom modules
from evals.router import load_dataset
from src.aloy.models import ARoute

# The routes a router can pick, kept in sync w/ the ARoute model
ROUTES: tuple[str, ...] = get_args(ARoute.model_fields["route"].annotation)


def latest_iteration(dataset: list[dict[str, Any]]) -> int | None:
    """
    Find the most recent iteration that has results recorded.

    Args:
        dataset (list[dict[str, Any]]): The dataset entries

    Returns:
        int | None: The latest iteration number, or None if the router hasn't been run yet
    """
    run = [it["iteration"] for entry in dataset for it in entry["iterations"] if it["result"] is not None]

    return max(run, default=None)


def results(dataset: list[dict[str, Any]], i: int) -> dict[str, dict[str, Any]]:
    """
    Pull one iteration's results out of a dataset, keyed by entry id.

    Args:
        dataset (list[dict[str, Any]]): The dataset entries
        i (int): The iteration number

    Returns:
        dict[str, dict[str, Any]]: Entry id -> its expected route, result, and latency
    """
    return {
        entry["id"]: {
            "prompt": entry["prompt"],
            "expected": entry["expected_result"],
            "result": it["result"],
            "latency_ms": it["latency_ms"],
        }
        for entry in dataset
        for it in entry["iterations"]
        if it["iteration"] == i and it["result"] is not None
    }


def scores(pairs: list[tuple[str, str]], route: str) -> dict[str, float]:
    """
    Compute precision, recall, and F1 for one route, treating it as the positive class.
    An errored call counts as a miss: a false negative for the expected route, and no false positive.

    Args:
        pairs (list[tuple[str, str]]): (expected, predicted) route pairs
        route (str): The route to score

    Returns:
        dict[str, float]: The route's precision, recall, and F1
    """
    tp = sum(expected == route and predicted == route for expected, predicted in pairs)
    fp = sum(expected != route and predicted == route for expected, predicted in pairs)
    fn = sum(expected == route and predicted != route for expected, predicted in pairs)

    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0

    return {"precision": precision, "recall": recall, "f1": f1}


def p95(latencies: list[float]) -> float:
    """
    Compute the P95 latency, interpolating within the observed range.
    NOTE: With only 20 samples, P95 sits between the 2 slowest calls.

    Args:
        latencies (list[float]): Per-call latencies in milliseconds

    Returns:
        float: The P95 latency in milliseconds
    """
    if len(latencies) < 2:
        return latencies[0]

    return statistics.quantiles(latencies, n=100, method="inclusive")[94]


def metrics(runs: dict[str, dict[str, Any]]) -> dict[str, float]:
    """
    Compute every metric for one router's iteration: per-route and macro-averaged precision, recall,
    and F1, plus error count and latency stats (median, P95, max).

    Args:
        runs (dict[str, dict[str, Any]]): One iteration's results, as returned by results()

    Returns:
        dict[str, float]: Metric name -> value
    """
    pairs = [(r["expected"], r["result"]) for r in runs.values()]
    latencies = sorted(r["latency_ms"] for r in runs.values())

    # Score each route as the positive class, then macro-average so both routes count equally
    per_route = {route: scores(pairs, route) for route in ROUTES}

    out: dict[str, float] = {}
    for route, s in per_route.items():
        for metric, value in s.items():
            out[f"{route} {metric}"] = value
    for metric in ("precision", "recall", "f1"):
        out[f"macro {metric}"] = sum(s[metric] for s in per_route.values()) / len(per_route)

    out["errors"] = sum(r["result"].startswith("error:") for r in runs.values())
    out["latency median (ms)"] = statistics.median(latencies)
    out["latency p95 (ms)"] = p95(latencies)
    out["latency max (ms)"] = latencies[-1]

    return out


def compare(a: str = "jev", b: str = "claude") -> None:
    """
    Compare the most recent iteration of router a against the most recent iteration of router b:
    a side-by-side metrics table, then every prompt either router got wrong.

    Args:
        a (str): The first router, e.g. "jev"
        b (str): The second router, e.g. "claude"
    """
    runs: dict[str, dict[str, dict[str, Any]]] = {}
    header: list[str] = []

    for name in (a, b):
        dataset = load_dataset(name)
        i = latest_iteration(dataset)
        if i is None:
            print(f"{name} has no results yet, run it first")
            return

        runs[name] = results(dataset, i)
        header.append(f"{name} (iter {i})")

    stats = {name: metrics(runs[name]) for name in (a, b)}

    print(f"\n=== {header[0]} vs {header[1]}")
    print(f"{'metric':<22} {header[0]:>16} {header[1]:>16}")
    for metric in stats[a]:
        fmt = ".2f" if metric.split()[-1] in ("precision", "recall", "f1") else ".0f"
        print(f"{metric:<22} {stats[a][metric]:>16{fmt}} {stats[b][metric]:>16{fmt}}")

    # Every prompt at least one router got wrong, matched up by id across the two datasets
    misses = [
        id
        for id in runs[a]
        if any(runs[name].get(id, {}).get("result") != runs[a][id]["expected"] for name in (a, b))
    ]

    print(f"\n--- prompts either router missed ({len(misses)})")
    for id in misses:
        expected = runs[a][id]["expected"]
        got = {name: (runs[name].get(id) or {}).get("result", "not run") for name in (a, b)}
        print(f"{id}  expected {expected:<11} {a}: {got[a]:<11} {b}: {got[b]:<11} {runs[a][id]['prompt']!r}")

    return


def main():
    """
    Report only, e.g. `uv run python -m evals.router.report`.
    """
    compare()

    return


if __name__ == "__main__":
    main()
