# FIT2082

Multi-agent insights analysis pipeline.

Overview
- This project restructures the application into four AI agents that work in tandem to analyze a dataset for a fixed set of insights defined in insights.json.
- Agents (each in its own module under src/agents/):
  - Profiler: inspects the dataset (columns, types, basic stats).
  - Planner: decides which insights to attempt based on the profile.
  - Coder: executes simple analysis stubs for each planned insight and retries on errors.
  - Evaluator+Feedback: reviews outputs after each stage and provides feedback; the pipeline iterates until satisfied or limits reached.

Current Implementation
- Deterministic (non-LLM) minimal baseline to enable end-to-end flow. Prompts/instructions for each insight can be added later to upgrade agents.
- Artifacts are saved under runs/<timestamp>/, including profile.json, plan.json, code_outcome.json, and feedback_*.json.

How to Run
- Default pipeline mode:
  - python -m src.main --mode pipeline --dataset pedestrian_data_tabulated.csv --insights insights.json
- Optional demo of the older LangGraph example chatbot:
  - python -m src.main --mode example

Files Added
- src/agents/profiler.py
- src/agents/planner.py
- src/agents/coder.py
- src/agents/evaluator.py
- src/pipeline.py
- src/__init__.py, src/agents/__init__.py (package markers)

Next Steps (to be done once insight prompts are ready)
- Replace placeholder logic in Coder with actual computations or LLM-assisted code generation per insight definition.
- Enhance Evaluator to perform stricter validation, threshold checks, and instruct agent revisions.
- Add persistence of intermediate iterations and richer error handling.
