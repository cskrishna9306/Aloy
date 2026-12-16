# Import standard packages
import argparse

# Import custom modules
from evals.router.report import compare
from evals.router.run import ROUTERS, run


def main():
    """
    Run the routing evals, then compare the latest Jev iteration against the latest Claude iteration,
    e.g. `uv run python -m evals.router.main --router all`.
    """
    parser = argparse.ArgumentParser(description="Run the routing evals, then compare Jev against Claude Haiku.")
    parser.add_argument("--router", choices=[*ROUTERS, "all"], default="all", help="Which router(s) to run before reporting")
    args = parser.parse_args()

    # First, run the selected routers over their datasets
    for name in ROUTERS if args.router == "all" else [args.router]:
        run(name)

    # Then, compare the most recent iteration from each router
    compare("jev", "claude")

    return


if __name__ == "__main__":
    main()
