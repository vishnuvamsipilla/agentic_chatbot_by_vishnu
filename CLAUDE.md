# CLAUDE.md

## What this project is

A **portfolio agentic chatbot** (Streamlit + LangGraph + Gemini), built to show in job interviews. It brings together
everything learned in the practice project, as one clean, deployable app.

- Practice project (source of the working code): `../agentic_chatbot_practice/` (see its `CLAUDE.md`,
  `tasks/CHATBOT_RECALL.md`, `LEARNING_ROADMAP.md`). Main sources: `tasks/backend_rag.py`, `tasks/app_rag.py`.
- Course reference (concepts only, outdated APIs): `../Complete-Agentic-AI-Course-main/LangGraph-Code/Agentic-Chatbot-using-LangGraph/`
- GitHub: `vishnuvamsipilla/agentic_chatbot_by_vishnu` (public)
- Live app: https://agentic-chatbot-vishnu.streamlit.app/

**Goals:** simple, clean code that the user can **explain line by line** in an interview. No extra complexity.
Production upgrades (FastAPI + frontend, Postgres, guardrails, real login) come **later**, from
`../agentic_chatbot_practice/LEARNING_ROADMAP.md`.

**How to help (important):** the user is a beginner and builds it **themselves, step by step**.
Give **one small piece at a time (usually one file)**, then wait for the user to confirm before the next. Never dump
several files at once. For each piece:
1. Explain the concept in simple English (what, why), with a small diagram.
2. Give the complete code to type, with comments, and explain it.
3. Say how to check it works.
4. Give a short **interview talking point**.
5. After the step works: update `docs/LEARNING_NOTES.md` + the progress table below, and remind the user to commit + push.
Don't write the project code into files unless the user asks.

## Decisions (agreed)

| Topic | Decision |
|---|---|
| Hosting | Streamlit Community Cloud (free). Its disk can be wiped on app restart / sleep / redeploy. Accepted for a demo |
| Python | **Default Python 3.14** (user's decision, 2026-12-20). If Streamlit Cloud doesn't support it at deploy time (step 8), switch then (e.g. `py -3.11 -m venv venv`) |
| Access control | One shared **access key** (`APP_ACCESS_KEY` in secrets), checked with `hmac.compare_digest`, `st.stop()` if wrong |
| Users | User types a **name** (identification, not authentication). Name is saved as **run metadata**: `config["metadata"] = {"username": ...}` → stored with each checkpoint |
| Threads per user | `checkpointer.list(None, filter={"username": name})`, dedupe with a dict (newest first). **No extra table** |
| Chat titles | First user message (`get_state(...).values["messages"][0].text[:30]`), nothing stored |
| Reload | `session_state` is wiped on reload; the user enters the name again → threads come back from `chatbot.db`. Optional: `st.query_params` for `?user=` |
| Cost / quota limits | Access key + **max file size 5 MB** (`MAX_FILE_SIZE_MB`, `st.chat_input(max_upload_size=...)`). Message cap + PDF page limit **skipped for now** (user's decision, 2026-12-20) |
| Secrets | Local: `.streamlit/secrets.toml` (gitignored). Cloud: app Secrets settings. Read with `st.secrets` |
| Packaging | **No** `pip install -e .`. `app.py` sits next to `agent/`, so `from agent.x import ...` works |

## Stack

Pinned in `requirements.txt` (same versions as the practice project): streamlit 1.68, langchain 1.7, langchain-core 1.9,
langgraph 1.3, langgraph-checkpoint-sqlite 3.2, langchain-google-genai 4.6, langchain-tavily 0.2, langchain-chroma 1.2,
chromadb 1.5, langchain-text-splitters 1.2, pypdf 7.4.

- Chat model: `init_chat_model("google_genai:gemini-3.5-flash-lite", timeout=60, max_retries=4)`
- Embeddings: `GoogleGenerativeAIEmbeddings(model="gemini-embedding-2-preview")`
- Run: `streamlit run app.py` from the project root

## Layout

```
app.py              Streamlit UI: access key + name screen, sidebar threads, chat, streaming, file upload (PDF/TXT/MD)
agent/config.py     settings + reads keys from st.secrets
agent/tools.py      web search tool (Tavily)
agent/rag.py        file ingest: PDF/TXT/MD (thread_id metadata) + search_uploaded_document tool
agent/graph.py      state, chat_node (retry on MALFORMED_FUNCTION_CALL), graph, SqliteSaver, get_user_threads
docs/LEARNING_NOTES.md   user's recall notes: what was used, why, what was learned, interview points
README.md           public project page (live link, diagram, decisions, limitations; demo video to add)
.streamlit/secrets.toml  local secrets (gitignored)
```

## Progress

| # | Step | Status |
|---|---|---|
| 1 | Project setup: repo, folders, venv, requirements, .gitignore, secrets | ✅ packages installed on 3.14 (imports OK) |
| 2 | Backend split: `config`, `tools`, `rag`, `graph` | ✅ all 4 files (user: no "how to check" and no test runs by me) |
| 3 | `app.py`: chat, streaming, tool status, file upload | ✅ 3a chat + streaming (history from `get_state`), 3b tool status, 3c file upload (`accept_file="multiple"`) |
| 4 | Name + access key screen, username metadata, `get_user_threads`, titles | ✅ 4a login, 4b username metadata + sidebar chats (callbacks) + titles + new chat + log out |
| 5 | Limits: messages per session, file size / PDF pages | ✅ file size (5 MB) · ⏭️ message cap + PDF pages skipped (user's decision) |
| 6 | Error handling polish | ✅ `friendly_error`, `logger.exception`, status box `state="error"` |
| 7 | README (demo video, diagram, design decisions, limitations) | ✅ written (2026-12-20). Video later: user uploads a < 10 MB mp4 by drag-drop in GitHub's README editor → `user-attachments` link at the `<!-- Demo video -->` comment. Not committed to the repo |
| 8 | Deploy to Streamlit Community Cloud | ✅ live: https://agentic-chatbot-vishnu.streamlit.app/ (2026-12-20) |
