"""All settings for the app in one place. Other files import from here."""

import os
from pathlib import Path

import streamlit as st

# ---------------- API keys ----------------
# st.secrets reads .streamlit/secrets.toml on my laptop,
# and the app's "Secrets" settings on Streamlit Cloud.
# The Gemini and Tavily classes look for their keys in environment
# variables, so we copy the keys there once, before they are created.
for key_name in ("GOOGLE_API_KEY", "TAVILY_API_KEY"):
    os.environ[key_name] = st.secrets[key_name]

if "LANGSMITH_API_KEY" in st.secrets:
    os.environ["LANGSMITH_TRACING"] = "true"
    os.environ["LANGSMITH_API_KEY"] = st.secrets["LANGSMITH_API_KEY"]
    os.environ["LANGSMITH_PROJECT"] = st.secrets.get(
        "LANGSMITH_PROJECT", "agentic-chatbot"
    )


# shared password for the app (checked in app.py, step 4)
APP_ACCESS_KEY = st.secrets["APP_ACCESS_KEY"]

# ---------------- Models ----------------
CHAT_MODEL = "google_genai:gemini-3.5-flash-lite"
EMBEDDING_MODEL = "gemini-embedding-2-preview"

# ---------------- File paths ----------------
# __file__ = agent/config.py → .parent = agent/ → .parent = project root
PROJECT_ROOT = Path(__file__).parent.parent
DB_PATH = PROJECT_ROOT / "chatbot.db"  # chat history (SqliteSaver)
CHROMA_DIR = PROJECT_ROOT / "chroma_db"  # PDF chunks + embeddings

# ---------------- Web search ----------------
WEB_MAX_RESULTS = 3  # fewer results = smaller prompt = fewer tokens

# ---------------- RAG ----------------
CHUNK_SIZE = 1000  # characters per chunk
CHUNK_OVERLAP = 50  # characters shared between neighbour chunks
SEARCH_K = 4  # how many chunks to give the model per search
MAX_FILE_SIZE_MB = 5  # bigger uploads are rejected (protects time + embedding quota)
