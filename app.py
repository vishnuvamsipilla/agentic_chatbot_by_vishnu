"""Streamlit UI for the agentic chatbot."""

import hmac
import logging
import uuid

import streamlit as st
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage

from agent.config import APP_ACCESS_KEY, MAX_FILE_SIZE_MB
from agent.graph import chatbot, get_user_threads
from agent.rag import SUPPORTED_TYPES, get_thread_files, ingest_file

# full errors go to the terminal (and Streamlit Cloud's logs), not to the user
logger = logging.getLogger(__name__)

# must be the first Streamlit command
st.set_page_config(page_title="Agentic Chatbot", page_icon="🤖")
st.title("🤖 Agentic Chatbot")


# ---------------- Login (name + access key) ----------------
def login_screen():
    """Ask for a name and the shared access key. Saves the name in session_state."""
    st.write("Enter your name and the access key to start chatting.")
    # st.form = the page doesn't re-run on every key press, only on the button click
    with st.form("login"):
        name = st.text_input("Your name")
        access_key = st.text_input("Access key", type="password")  # shows ••••
        submitted = st.form_submit_button("Start chatting")

    if submitted:
        # compare_digest takes the same time for right and wrong keys,
        # so nobody can guess the key from how fast the answer comes back
        if not hmac.compare_digest(access_key.encode(), APP_ACCESS_KEY.encode()):
            st.error("Wrong access key.")
        elif not name.strip():
            st.error("Please enter your name.")
        else:
            # strip + lower → "Ravi " and "ravi" are the same user
            st.session_state["username"] = name.strip().lower()
            st.rerun()  # run again from the top, now logged in


if "username" not in st.session_state:
    login_screen()
    st.stop()  # nothing below runs until the user is logged in

# ---------------- Session ----------------
# app.py re-runs on every click; session_state is the only thing that survives.
# One thread_id = one conversation in chatbot.db.
if "thread_id" not in st.session_state:
    st.session_state["thread_id"] = str(uuid.uuid4())

config = {
    "configurable": {"thread_id": st.session_state["thread_id"]},
    # saved with every checkpoint → lets us find "this user's chats" later
    "metadata": {"username": st.session_state["username"]},
}


# ---------------- Show the saved chat ----------------
def load_messages(config: dict) -> list:
    """The messages saved in chatbot.db for this thread ([] for a new chat)."""
    state = chatbot.get_state(config)
    return state.values.get("messages", [])


# ---------------- Sidebar: my chats ----------------
def get_chat_title(thread_id: str) -> str:
    """The first user message of a chat, cut to 30 characters."""
    for message in load_messages({"configurable": {"thread_id": thread_id}}):
        if isinstance(message, HumanMessage):
            title = message.text
            return title[:30] + ("..." if len(title) > 30 else "")
    return "New chat"


# button callbacks: they run BEFORE the script re-runs, so the page
# is drawn with the new thread_id straight away (no st.rerun needed)
def start_new_chat():
    st.session_state["thread_id"] = str(uuid.uuid4())


def open_chat(thread_id: str):
    st.session_state["thread_id"] = thread_id


def log_out():
    st.session_state.clear()  # forget username + thread → login screen again


with st.sidebar:
    st.write(f"👤 **{st.session_state['username']}**")
    st.button("➕ New chat", on_click=start_new_chat, width="stretch")
    st.button("Log out", on_click=log_out, width="stretch")

    # files uploaded in this chat (read from Chroma, so it survives reloads)
    files = get_thread_files(st.session_state["thread_id"])
    if files:
        st.caption("📎 Files in this chat: " + ", ".join(files))

    st.subheader("My chats")
    for thread_id in get_user_threads(st.session_state["username"]):
        is_current = thread_id == st.session_state["thread_id"]
        st.button(
            get_chat_title(thread_id),
            key=thread_id,  # every button needs a unique key
            on_click=open_chat,
            args=(thread_id,),  # passed to open_chat(thread_id)
            type="primary" if is_current else "secondary",  # highlight the open chat
            width="stretch",
        )


# ---------------- Show the current chat ----------------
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
def friendly_error(error: Exception) -> str:
    """Turn a technical error into a short message for the user."""
    text = str(error).lower()
    if "429" in text or "resource_exhausted" in text or "quota" in text:
        return "The AI service's free quota is used up for now. Please try again later."
    if "timeout" in text or "timed out" in text or "503" in text:
        return "The AI service is busy or slow right now. Please try again in a minute."
    return "Something went wrong while answering. Please try again."


def stream_answer(user_input: str):
    """Yield the model's answer piece by piece, and show a status box while tools run."""
    status = None  # the status box, created only if a tool is used
    used = []  # friendly labels of the tools used in this answer

    try:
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
    except Exception:
        # stop the spinner in the status box, then let the caller show the message
        if status is not None:
            status.update(label="❌ Something went wrong", state="error")
        raise

    # the stream ended → the tools are done
    if status is not None:
        status.update(label="✅ Searched " + " and ".join(used), state="complete")


# ---------------- New message (text and/or files) ----------------
submission = st.chat_input(
    f"Ask anything, or attach a file (max {MAX_FILE_SIZE_MB} MB)",
    accept_file="multiple",  # 📎 button, more than one file allowed
    file_type=SUPPORTED_TYPES,  # same list as the backend: pdf, txt, md
    max_upload_size=MAX_FILE_SIZE_MB,  # per file, in MB; bigger files are rejected
)

if submission:
    # 1) files first, so the question below can already search them
    for uploaded in submission.files:
        with st.spinner(f"Reading {uploaded.name}..."):
            try:
                n_chunks = ingest_file(
                    uploaded.getvalue(), uploaded.name, st.session_state["thread_id"]
                )
                st.toast(f"✅ {uploaded.name}: {n_chunks} chunks added", icon="📎")
            except ValueError as error:  # our own clear messages (e.g. scanned PDF)
                st.error(f"Could not read {uploaded.name}: {error}")
            except Exception as error:
                logger.exception("File upload failed: %s", uploaded.name)
                st.error(f"Could not read {uploaded.name}. {friendly_error(error)}")

    # 2) the question (can be empty if the user only attached a file)
    if submission.text:
        with st.chat_message("user"):
            st.markdown(submission.text)

        with st.chat_message("assistant"):
            try:
                st.write_stream(stream_answer(submission.text))
            except Exception as error:
                logger.exception("Answer failed")  # full traceback in the log
                st.error(friendly_error(error))  # short message for the user
    elif submission.files:
        st.info("File added. Ask me a question about it.")
