import os
from langchain_core.prompts import ChatPromptTemplate
from langchain.chat_models import init_chat_model
from langchain_community.tools import E2BDataAnalysisTool
from dotenv import load_dotenv

if __name__ == "__main__":
    load_dotenv()

    if not os.environ.get("OPENAI_API_KEY"):
        raise Exception("OPENAI_API_KEY not set")
    if not os.environ.get("E2B_API_KEY"):
        raise Exception("E2B_API_KEY not set")

