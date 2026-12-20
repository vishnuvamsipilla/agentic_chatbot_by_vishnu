# 🤖 Agentic Chatbot (LangGraph + Gemini + Streamlit)

An AI chat assistant that **decides for itself** when to search the web or the files you upload, then answers with
sources. Each user gets their own saved conversations.

**🔗 Live demo:** https://agentic-chatbot-vishnu.streamlit.app/ (needs an access key, ask me for one)

<!-- Demo video: drag the .mp4 into this file in GitHub's editor and keep the generated link on its own line here -->

## Features

- **Agent with tools:** the model chooses between answering directly, 🔎 **web search** (Tavily) and 📄 **searching
  uploaded files** (RAG), and can use both in one answer.
- **Chat with your files:** attach PDF, TXT or Markdown files (max 5 MB each) in the chat box. Answers cite the file
  and page.
- **Streaming answers** token by token, with a live status box while a tool is running.
- **Saved conversations:** every chat is stored in SQLite and listed in the sidebar per user, titled by its first
  message.
- **Access key** in front of the app, and friendly error messages (quota used up, service busy) instead of tracebacks.

## How it works

```
 ┌────────── app.py (Streamlit) ──────────┐          ┌────────── agent/ (LangGraph) ──────────────┐
 access key + name screen                            graph.py:  START → chat_node ⇄ tools → END
 sidebar: my chats (from chatbot.db)     ──stream──▶   tools.py: web search (Tavily)
 chat box (+ file upload)                ◀─tokens──    rag.py:   search_uploaded_document (Chroma)
 status box: 📄 files / 🔎 web                         SqliteSaver: messages per thread_id (+ username)
```

1. The user's message goes to a **LangGraph** graph. `chat_node` calls **Gemini** with the tools bound.
2. If the model asks for a tool, a `ToolNode` runs it and the result goes back to the model. This loops until the model
   answers without a tool call.
3. After every step, a **SqliteSaver** checkpointer saves the conversation under its `thread_id`, tagged with the
   username.
4. Uploaded files are split into chunks, embedded with Gemini embeddings and stored in **Chroma**. Each chunk is tagged
   with the chat's `thread_id`, so a chat only searches its own files.

## Tech stack

| Part | Tool |
|---|---|
| Agent / orchestration | LangGraph 1.3, LangChain 1.7 |
| LLM | Google Gemini (`gemini-3.5-flash-lite`) via `init_chat_model` |
| Embeddings + vector store | Gemini embeddings, Chroma |
| Web search | Tavily |
| Memory | LangGraph `SqliteSaver` (SQLite) |
| UI + hosting | Streamlit, Streamlit Community Cloud |

## Design decisions

| Decision | Why |
|---|---|
| Chat history read from the checkpointer, not copied into `session_state` | one source of truth; nothing to keep in sync |
| Username stored in **checkpoint metadata** | "my chats" is a metadata filter on the checkpointer, no extra users table |
| `thread_id` read from LangGraph's `RunnableConfig` inside the RAG tool | the LLM only sends the query, so it can't search another chat's files |
| One Chroma collection, chunks tagged with `thread_id` | simple storage, isolated retrieval per chat |
| System prompt built on every call, not saved in state | prompt changes apply to old chats too, and the date stays correct |
| Retry on Gemini `MALFORMED_FUNCTION_CALL` | a known intermittent Gemini issue; retrying usually fixes it |
| Access key checked with `hmac.compare_digest` + `st.stop()` | constant-time comparison; nothing (no LLM call) runs without it |
| All settings in `agent/config.py`, secrets from `st.secrets` | same code locally (`secrets.toml`) and in the cloud (Secrets settings) |

## Run it locally

```bash
git clone https://github.com/vishnuvamsipilla/agentic_chatbot_by_vishnu.git
cd agentic_chatbot_by_vishnu
python -m venv venv
venv\Scripts\activate            # macOS / Linux: source venv/bin/activate
pip install -r requirements.txt
```

Create `.streamlit/secrets.toml`:

```toml
GOOGLE_API_KEY = "your-gemini-key"
TAVILY_API_KEY = "your-tavily-key"
APP_ACCESS_KEY = "choose-a-key"
```

Then run:

```bash
streamlit run app.py
```

## Project structure

```
app.py              Streamlit UI: login, sidebar chats, chat, streaming, file upload, error messages
agent/config.py     all settings + API keys from st.secrets
agent/tools.py      web search tool (Tavily)
agent/rag.py        file ingest (PDF / TXT / MD) + search_uploaded_document tool
agent/graph.py      state, chat node, LangGraph graph, SqliteSaver, get_user_threads
```

## Limitations (known, accepted for a demo)

- **Storage can be wiped:** Streamlit Community Cloud may reset its disk on restart, sleep or redeploy, which deletes
  `chatbot.db` and `chroma_db/` (old chats and uploaded files).
- **The name is identification, not authentication:** anyone with the access key who types the same name sees that
  user's chats.
- **No usage limits per user** besides the access key and the 5 MB file size limit.
- **Scanned PDFs** (images only) have no text to extract and are rejected.

## Next steps

- FastAPI backend + a separate frontend
- Postgres for chats and pgvector for documents (storage that survives restarts)
- Real login (OAuth), per-user quotas, guardrails
