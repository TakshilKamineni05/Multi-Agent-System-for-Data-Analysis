from __future__ import annotations

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List

from src.core.io import ensure_dir, load_catalog, new_run_dir, read_json, to_abs, write_json
from src.core.logging import get_logger
from src.core.schemas import InsightResult, PlanItem, Profile
from src.integrations.e2b import E2BSession
from src.agents.profiler import profile_csv
from src.agents.planner import make_plan
from src.agents.coder import run_plan_item
from src.agents.evaluator import evaluate_insight
from src.agents.reporter import render_report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True, help="Path to CSV data file")
    ap.add_argument("--catalog", required=True, help="Path to insight catalog JSON")
    ap.add_argument("--max-iters", type=int, default=1)
    args = ap.parse_args()

    run_dir = new_run_dir("outputs")
    logger = get_logger("orchestrator", run_dir / "logs" / "run.log")
    logger.info(f"Run dir: {run_dir}")

    data_path = to_abs(args.data)
    catalog = load_catalog(args.catalog)
    globals_cfg = catalog.get("globals", {})
    max_runtime_s = int(globals_cfg.get("max_runtime_s", 60))

    # Init E2B session
    session = E2BSession(run_dir)

    # Upload CSV to sandbox (or fallback local path)
    dataset_remote_path = session.upload_file(data_path)

    # Profile
    profile = profile_csv(data_path)

    # Evaluate profile structurally (basic)
    if profile.n_rows <= 0:
        logger.error("Empty dataset. Aborting.")
        return

    # Plan
    plan_items: List[PlanItem] = make_plan(profile, catalog)

    # Execute per insight via Coder → Evaluator with retries ≤1 for stages
    insight_results: List[InsightResult] = []

    for item in plan_items:
        if not item.applicable:
            insight_results.append(InsightResult(
                insight_id=item.insight_id,
                status="skipped",
                metrics={},
                evidence={"plots": [], "tables": []},
                notes=item.reason or "not_applicable",
            ))
            continue
        # Coder
        result, code_used = run_plan_item(session, item, dataset_remote_path, max_runtime_s, run_dir)
        # Evaluator
        eval_report = evaluate_insight(item, result, run_dir, code_used)
        if not eval_report.passed and args.max_iters > 0:
            # One retry: run coder again (self-debug already inside)
            logger.info(f"Retrying insight {item.insight_id} due to evaluation issues: {eval_report.issues}")
            result, code_used = run_plan_item(session, item, dataset_remote_path, max_runtime_s, run_dir)
            eval_report = evaluate_insight(item, result, run_dir, code_used)
        insight_results.append(result)

    # Reporter
    render_report(insight_results, plan_items, catalog, run_dir)

    logger.info(f"Done. See {run_dir}")


if __name__ == "__main__":
    main()
