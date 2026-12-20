"""Streamlit UI for the agentic chatbot."""

import uuid

import streamlit as st
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from agent.graph import chatbot

# must be the first Streamlit command
st.set_page_config(page_title="Agentic Chatbot", page_icon="🤖")
st.title("🤖 Agentic Chatbot")

# ---------------- Session ----------------
# app.py re-runs on every click; session_state is the only thing that survives.
# One thread_id = one conversation in chatbot.db.
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = str(uuid.uuid4())

config = {"configurable": {"thread_id": st.session_state["thread_id"]}}


# ---------------- Show the saved chat ----------------
def load_messages(config: dict) -> list:
    """The messages saved in chatbot.db for this thread ([] for a new chat)."""
    state = chatbot.get_state(config)
    return state.values.get("messages", [])


for message in load_messages(config):
    if isinstance(message, HumanMessage):
        with st.chat_message("user"):
            st.markdown(message.text)
    # skip AI messages that only ask for a tool (no text) and ToolMessages (raw results)
    elif isinstance(message, AIMessage) and message.text:
        with st.chat_message("assistant"):
            st.markdown(message.text)

# tool name (from agent/) → friendly words for the status box
TOOL_LABELS = {
    "search_uploaded_document": "📄 your files",
    "tavily_search": "🔎 the web",
}


# ---------------- Streaming ----------------
def stream_answer(user_input: str):
    """Yield the model's answer piece by piece, and show a status box while tools run."""
    status = None  # the status box, created only if a tool is used
    used = []  # friendly labels of the tools used in this answer

    for chunk, metadata in chatbot.stream(
        {"messages": [HumanMessage(content=user_input)]},
        config=config,
        stream_mode="messages",  # token by token, not node by node
    ):
        # only chunks from the model; tool results come from the "tools" node
        if metadata["langgraph_node"] != "chat_node" or not isinstance(
            chunk, AIMessageChunk
        ):
            continue

        # 1) the model asks for a tool → the chunk carries its name (before the tool runs)
        for call in chunk.tool_call_chunks:
            name = call.get("name")  # only the first piece of a tool call has the name
            if not name:
                continue
            label = TOOL_LABELS.get(name, f"🛠️ {name}")
            if label in used:
                continue  # same tool again → nothing new to show
            used.append(label)
            if status is None:
                status = st.status(f"Searching {label}...")
            else:
                status.update(
                    label=f"Searching {label}..."
                )  # e.g. files first, then the web
            status.write(f"Searching {label}")  # list of steps inside the box

        # 2) normal answer text → to the chat
        if chunk.text:
            yield chunk.text

    # the stream ended → the tools are done
    if status is not None:
        status.update(label="✅ Searched " + " and ".join(used), state="complete")


# ---------------- New message ----------------
if user_input := st.chat_input("Ask me anything"):
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        st.write_stream(stream_answer(user_input))
