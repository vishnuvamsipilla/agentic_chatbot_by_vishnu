"""Tools the agent can call (besides the PDF search tool in rag.py)."""

from langchain_tavily import TavilySearch

# importing config first puts TAVILY_API_KEY into the environment,
# so TavilySearch can find it when it is created below
from agent.config import WEB_MAX_RESULTS

# Web search tool. LangChain builds the tool description from this class,
# so Gemini knows when to call it and what arguments to send (query, ...).
web_search = TavilySearch(
    max_results=WEB_MAX_RESULTS,  # fewer results = smaller prompt = fewer tokens
    topic="general",  # "news" = news only, "finance" = finance only
)
