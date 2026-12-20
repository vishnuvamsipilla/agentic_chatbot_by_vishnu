# Learning Notes – Agentic Chatbot

My recall file for this project: **what I used, why I used it, what I learned**, and **what to say in an interview**.
One section per build step. Read it before an interview.

## The app in one picture

```
 ┌────────── app.py (Streamlit) ──────────┐          ┌────────── agent/ (LangGraph) ──────────────┐
 access key + name screen                            graph.py:  START → chat_node ⇄ tools → END
 sidebar: my threads (from chatbot.db)   ──stream──▶   tools.py: web search (Tavily)
 chat box (+ PDF upload)                 ◀─tokens──    rag.py:   search_uploaded_document (Chroma)
 status box: 📄 document / 🔎 web                      SqliteSaver: messages per thread_id (+ username)
```

## Step summary

| # | Step | What I learned |
|---|---|---|
| 1 | Project setup | venv per project, pinned requirements, `.gitignore`, secrets outside code |
| 2 | Backend split | 🔄 `config.py` (settings + `st.secrets`), `tools.py` (Tavily), `rag.py` (PDF/TXT/MD + per-chat search) done |
| 3 | Streamlit app | ⏳ |
| 4 | Users + threads | ⏳ |
| 5 | Limits | ⏳ |
| 6 | Error handling | ⏳ |
| 7 | README | ⏳ |
| 8 | Deploy | ⏳ |

---

## Step 1 – Project setup

**What I did**
- Created the GitHub repo first, then cloned it (`git clone ...`), so git was connected from the start.
- Folder structure: `app.py` (UI) + `agent/` (backend logic), one job per file.
- A venv just for this project, with my default Python (3.14). If Streamlit Cloud doesn't support it, I'll switch at deploy time.
- `requirements.txt` with **pinned** versions (`==`).
- `.gitignore` for secrets, local databases, venv.
- Keys in `.streamlit/secrets.toml` (local only).

**Why**
| Thing | Why |
|---|---|
| Separate venv | no mix-up with other projects' packages (I had Pylance errors from the wrong venv before) |
| Pinned versions | the cloud installs exactly what I tested; no surprise upgrades |
| `.gitignore` | API keys and local data must never reach GitHub |
| `secrets.toml` | Streamlit reads it with `st.secrets`; on the cloud I paste the same content into the Secrets settings |
| No `pip install -e .` | `app.py` is next to `agent/`, so imports just work. A plain `pip install .` copies the code and new files are missed (I hit this bug in practice) |

**Commands to remember**
```powershell
python -m venv venv                # venv with the default Python (py -3.11 -m venv venv = a specific version)
.\venv\Scripts\Activate.ps1        # activate it
pip install -r requirements.txt
git status                         # ALWAYS check before commit: no secrets.toml / venv / .env
git add . ; git commit -m "..." ; git push
```

**Gotchas**
- `python -m venv venv` copies whatever Python `python` points to (3.14 here). `py -3.11 -m venv venv` picks a specific version.
- Best practice: the same Python version locally and in the cloud. Check the cloud's supported versions before deploying.
- In a multi-root VS Code workspace, **Python: Select Interpreter** asks for the folder first. Pick this project.
- Create `.gitignore` **before** the first `git add .`.

**Interview talking point**
> "Secrets never live in the code: locally they're in `.streamlit/secrets.toml`, which is gitignored, and in production
> they're in Streamlit Cloud's secrets settings. Dependencies are pinned, so the deployed app runs the exact versions
> I tested."

---

## Step 2 – Backend split (`agent/`)

The practice project had everything in one `backend_rag.py`. Here it is split into files with **one job each**.

### 2a. `agent/config.py`: all settings in one place

**What I did**
- Model names, file paths, web search and RAG numbers as UPPER_CASE constants.
- Keys read with `st.secrets[...]` and copied into `os.environ` once.
- Paths built from `Path(__file__).parent.parent` (the project root).

**Why**
| Thing | Why |
|---|---|
| One settings file | change a value in one place, not hunt through every file |
| `st.secrets` instead of `.env` + `load_dotenv()` | works the same locally (`secrets.toml`) and on Streamlit Cloud (Secrets settings), no `python-dotenv` needed |
| Copy keys to `os.environ` | Gemini and Tavily classes read `GOOGLE_API_KEY` / `TAVILY_API_KEY` from env vars, so other files never touch keys |
| `st.secrets["X"]` (brackets) | a missing key fails right away with a clear error |
| `Path(__file__)` paths | `chatbot.db` lands in the project root no matter where I start the app |

**Gotchas**
- `secrets.toml` is TOML: text values **need quotes** (`KEY = "value"`). Without them: `Invalid value (at line 1, ...)`.
- Running `python -c "from agent import config"` outside `streamlit run` shows a "missing ScriptRunContext" warning. That's harmless.

**Interview talking point**
> "All configuration lives in one module. Secrets come from `st.secrets`, so the same code runs locally with a
> gitignored `secrets.toml` and in the cloud with the platform's secret manager. Keys never get into the code or git."

### 2b. `agent/tools.py`: web search tool

**What I did**
- `web_search = TavilySearch(max_results=WEB_MAX_RESULTS, topic="general")`.

**Why**
| Thing | Why |
|---|---|
| Separate tools file | adding a tool later touches only this file; `graph.py` just gets the list |
| Ready-made `TavilySearch` | already has a name (`tavily_search`), description and argument schema. The LLM reads them to decide when to call it |
| `max_results=3` | each result goes into the prompt: fewer = cheaper + faster |
| Import from `agent.config` first | importing config puts `TAVILY_API_KEY` into `os.environ` before Tavily is created |

**Interview talking point**
> "Tools live in their own module. The LLM decides when to call a tool from its name, description and schema.
> I cap web results at 3 to keep the prompt small."

### 2c. `agent/rag.py`: file upload (PDF, TXT, MD) + search tool

**What I did**
- Setup once on import: Gemini `embeddings`, a `Chroma` store saved in `chroma_db/`, and a `RecursiveCharacterTextSplitter`.
- Loaders: `load_pdf` (one Document per page, with `page`), `load_text` (whole file, no `page`), and `load_file`, which picks one by extension.
- `ingest_file`: load → split → tag each chunk with `thread_id` → delete an old copy of the same file → embed + save.
- `search_uploaded_document` tool: top `SEARCH_K` chunks, **filtered by this chat's `thread_id`**, with `[file, page N]` sources.
- Added `.txt` / `.md` support (not in the practice project). `SUPPORTED_TYPES` is shared with the upload box in `app.py`.

**Why**
| Thing | Why |
|---|---|
| RAG instead of sending the whole file | a big file every message = too many tokens; fetch only the matching chunks |
| `thread_id` in chunk metadata + filter | one shared collection, but each chat only sees its own files |
| `config: RunnableConfig` in the tool | LangGraph fills it in; the model only sends `query`, so it can't search another chat's files |
| `chunk_overlap` | a sentence cut at a chunk border is still whole in one chunk |
| Delete before add | uploading the same file twice doesn't give duplicate results |
| One `load_file` router | only *loading* depends on file type; split/tag/embed/search stay the same |
| `decode("utf-8-sig", errors="replace")` | drops the Windows BOM mark; odd bytes become `�` instead of crashing |
| No `page` key for text files | Chroma metadata can't hold `None`, so I leave the key out and use `.get("page")` |

**Gotchas**
- Scanned PDFs are images, so they have no text. `ingest_file` raises a clear `ValueError` that the app shows.
- I renamed `ingest_pdf` → `ingest_file` because it handles all types now.
- Importing `rag.py` creates the `chroma_db/` folder (gitignored).

**Interview talking point**
> "Ingestion is a pipeline: load → split → tag → embed → store. Only the load step depends on file type, so adding
> TXT/Markdown was one small loader. Every chunk carries a `thread_id`, and the search tool reads that id from LangGraph's
> config, not from the LLM, so documents are isolated per conversation."

<!-- Next: 2d. agent/graph.py -->
