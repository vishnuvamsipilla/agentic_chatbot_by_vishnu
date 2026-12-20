"""The agent: state, chat node, graph with tools, and chat memory (SQLite)."""

import sqlite3
from datetime import date
from typing import Annotated, TypedDict

from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessage, BaseMessage, SystemMessage
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import START, StateGraph
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition

from agent.config import CHAT_MODEL, DB_PATH
from agent.rag import search_uploaded_document
from agent.tools import web_search

# ---------------- Model + tools ----------------
llm = init_chat_model(CHAT_MODEL, timeout=60, max_retries=4)

tools = [web_search, search_uploaded_document]
# the model now KNOWS about the tools (it can ask for them, not run them)
llm_with_tools = llm.bind_tools(tools)

MAX_TOOL_CALL_RETRIES = 3


def build_system_prompt() -> str:
    # built on every call, so the date stays correct even if the app runs for days
    return (
        f"You are a helpful assistant. Today's date is {date.today():%B %d, %Y}. "
        "If the user asks about an uploaded document/file/PDF, ALWAYS use search_uploaded_document "
        "and answer only from what it returns; cite the file name (and page, if given). "
        "If it finds nothing, say so. "
        "Use the web search tool for recent or current information (news, prices, events) "
        "and mention the links. Answer general questions directly without tools."
    )


# ---------------- State ----------------
class ChatState(TypedDict):
    # add_messages = APPEND new messages to the list (don't replace it)
    messages: Annotated[list[BaseMessage], add_messages]


# ---------------- Node ----------------
def chat_node(state: ChatState):
    # the system prompt is added on every call, NOT saved in the state
    messages = [SystemMessage(content=build_system_prompt())] + state["messages"]

    # Gemini sometimes returns a broken tool call (finish_reason MALFORMED_FUNCTION_CALL).
    # Asking again usually works, so we retry a few times.
    for attempt in range(MAX_TOOL_CALL_RETRIES):
        response = llm_with_tools.invoke(messages)
        if response.response_metadata.get("finish_reason") != "MALFORMED_FUNCTION_CALL":
            return {"messages": [response]}
        print(
            f"[chat_node] malformed tool call, retry {attempt + 1}/{MAX_TOOL_CALL_RETRIES}"
        )

    return {
        "messages": [
            AIMessage(
                content="Sorry, I couldn't run the search this time. Please try again."
            )
        ]
    }


# ---------------- Memory ----------------
# check_same_thread=False: Streamlit runs the app in several threads, which share this connection
conn = sqlite3.connect(DB_PATH, check_same_thread=False)
checkpointer = SqliteSaver(conn)

# ---------------- Graph ----------------
graph = StateGraph(ChatState)
graph.add_node("chat_node", chat_node)
graph.add_node("tools", ToolNode(tools))

graph.add_edge(START, "chat_node")
# tool call → "tools", otherwise → END
graph.add_conditional_edges("chat_node", tools_condition)
graph.add_edge("tools", "chat_node")  # after a tool, the model reads the result

chatbot = graph.compile(checkpointer=checkpointer)


# ---------------- Helpers for the app ----------------
def get_user_threads(username: str) -> list[str]:
    """This user's thread ids, newest first."""
    # every checkpoint saved with config["metadata"]["username"] can be filtered on it
    checkpoints = checkpointer.list(None, filter={"username": username})
    # one thread has many checkpoints → dict.fromkeys removes repeats and keeps the order
    # (list() returns the newest first, so the newest thread stays on top)
    thread_ids = (c.config["configurable"]["thread_id"] for c in checkpoints)
    return list(dict.fromkeys(thread_ids))
