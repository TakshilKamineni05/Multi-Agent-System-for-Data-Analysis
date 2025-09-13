from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from multi_agent.profiler import Profiler
from multi_agent.planner import Planner
from multi_agent.coder import Coder
from multi_agent.evaluator import Evaluator
from multi_agent.summary import SummaryAgent


class Pipeline:
    def __init__(self, dataset_path: str, insights_path: str, runs_dir: str | None = None):
        self.dataset_path = dataset_path
        self.insights_path = insights_path
        self.evaluator = Evaluator()
        self.runs_dir = Path(runs_dir) if runs_dir else Path("runs") / datetime.now().strftime("%Y%m%d-%H%M%S")
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def load_insights(self) -> List[Dict]:
        with open(self.insights_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def run(self, max_iterations: int = 2) -> Dict:
        insights = self.load_insights()

        # 1) Profiler -> Evaluator (iterate lightly)
        profiler = Profiler(self.dataset_path)
        profile = profiler.run()
        fb_profile = self.evaluator.review_profile(profile)
        p_iters = 1
        while not fb_profile.ok and p_iters < max_iterations:
            # For now, rerun once; future: adjust profiler sampling/logic per feedback
            profile = profiler.run()
            fb_profile = self.evaluator.review_profile(profile)
            p_iters += 1

        # 2) Planner -> Evaluator (iterate lightly)
        planner = Planner(insights)
        plan = planner.run(profile)
        fb_plan = self.evaluator.review_plan(plan)
        pl_iters = 1
        while not fb_plan.ok and pl_iters < max_iterations:
            plan = planner.run(profile)
            fb_plan = self.evaluator.review_plan(plan)
            pl_iters += 1

        # 3) Coder -> Evaluator loop (iterate until ok or max_iterations)
        coder = Coder(self.dataset_path)
        outcome = coder.run(profile, plan)
        fb_code = self.evaluator.review_code(plan, outcome)

        iters = 1
        while not fb_code.ok and iters < max_iterations:
            # For now, a simple retry: rerun coder (future: adjust based on feedback messages)
            outcome = coder.run(profile, plan)
            fb_code = self.evaluator.review_code(plan, outcome)
            iters += 1

        # 4) Summary agent aggregates everything
        summarizer = SummaryAgent()
        summary = summarizer.run(profile, plan, outcome, fb_profile, fb_plan, fb_code)

        # Persist artifacts
        self._save_json("profile.json", asdict(profile))
        self._save_json("plan.json", {
            "items": [asdict(it) for it in plan.items],
            "notes": plan.notes,
        })
        self._save_json("feedback_profile.json", asdict(fb_profile))
        self._save_json("feedback_plan.json", asdict(fb_plan))
        self._save_json("code_outcome.json", {
            "results": [asdict(r) for r in outcome.results],
            "errors": outcome.errors,
        })
        self._save_json("feedback_code.json", asdict(fb_code))
        self._save_json("summary.json", asdict(summary))

        return {
            "profile": asdict(profile),
            "feedback_profile": asdict(fb_profile),
            "plan": {
                "items": [asdict(it) for it in plan.items],
                "notes": plan.notes,
            },
            "feedback_plan": asdict(fb_plan),
            "code_outcome": {
                "results": [asdict(r) for r in outcome.results],
                "errors": outcome.errors,
            },
            "feedback_code": asdict(fb_code),
            "summary": asdict(summary),
            "runs_dir": str(self.runs_dir),
        }

    def _save_json(self, name: str, obj):
        path = self.runs_dir / name
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)
