from __future__ import annotations

import argparse
from dotenv import load_dotenv

from src.core.io import load_catalog, new_run_dir, to_abs
from src.core.logging import get_logger
from src.integrations.e2b import E2BSession
from src.core.graph import build_graph


def main() -> None:
    load_dotenv()
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Path to CSV data file")
    ap.add_argument("--catalog", required=True, help="Path to insight catalog JSON")
    ap.add_argument("--max-retries", type=int, default=1)
    args = ap.parse_args()

    run_dir = new_run_dir("outputs")
    logger = get_logger("orchestrator", run_dir / "logs" / "run.log")
    logger.info(f"Run dir: {run_dir}")

    data_path = to_abs(args.data)
    catalog = load_catalog(args.catalog)
    globals_cfg = catalog.get("globals", {})
    max_runtime_s = int(globals_cfg.get("max_runtime_s", 60))

    # Init E2B session and upload CSV
    session = E2BSession(run_dir)
    dataset_remote_path = session.upload_file(data_path)

    # Build and run LangGraph app
    app = build_graph(session, max_runtime_s)
    initial_state = {
        "run_dir": run_dir,
        "dataset_remote_path": str(dataset_remote_path),
        "catalog": catalog,
        "retries_left": int(args.max_retries),
        "profile": None,
        "plans": [],
        "current_plan": None,
        "results": [],
        "last_result": None,
        "last_eval": None,
        "artifacts": [],
        "logs": [],
    }
    app.invoke(initial_state)

    logger.info(f"Done. See {run_dir}")


if __name__ == "__main__":
    main()

