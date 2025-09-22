All commands should be run from the project root, not the src directory. 

To install pip (one time) use `pip install uv`

To sync dependencies use `uv sync`

To run use `uv run python -m src.main`

Environment variables:

OPENAI_API_KEY=...
E2B_API_KEY=...

The OpenAI api key is not required if you override the OpenAI url with a local one and use OLLAMA instead. 
The E2B API key can be got with a free account on their website. 