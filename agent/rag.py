"""File upload (ingest: PDF, TXT, MD) + the tool that searches uploaded files."""

import io
from pathlib import Path

import pypdf
from langchain.tools import tool
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_core.runnables import RunnableConfig
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

# importing config first puts GOOGLE_API_KEY into the environment
from agent.config import (
    CHROMA_DIR,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    EMBEDDING_MODEL,
    SEARCH_K,
)

# NEW: file types we accept (app.py uses this list for the upload box too)
SUPPORTED_TYPES = ["pdf", "txt", "md"]

# ---------------- Setup (runs once, on import) ----------------
# embeddings = turns text into a list of numbers; similar meaning → similar numbers
embeddings = GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)

# vector store = a database that finds "nearest" numbers fast; saved to disk
vector_store = Chroma(
    collection_name="uploaded_docs",
    embedding_function=embeddings,
    persist_directory=str(CHROMA_DIR),
)

# splits long text into overlapping pieces, trying paragraphs → lines → words
splitter = RecursiveCharacterTextSplitter(
    chunk_size=CHUNK_SIZE,
    chunk_overlap=CHUNK_OVERLAP,
    add_start_index=True,  # remembers where each chunk started
)


# ---------------- Loaders: file bytes → Documents ----------------
def load_pdf(file_bytes: bytes, file_name: str) -> list[Document]:
    """One Document per PDF page that has text."""
    reader = pypdf.PdfReader(
        io.BytesIO(file_bytes)
    )  # BytesIO = "pretend these bytes are a file"
    docs = []
    for page_number, page in enumerate(
        reader.pages, start=1
    ):  # start=1 → human page numbers
        text = page.extract_text() or ""
        if text.strip():  # skip empty / scanned pages
            docs.append(
                Document(
                    page_content=text,
                    metadata={"file_name": file_name, "page": page_number},
                )
            )
    return docs


# NEW
def load_text(file_bytes: bytes, file_name: str) -> list[Document]:
    """The whole .txt / .md file as one Document (the splitter cuts it up later)."""
    # utf-8-sig = UTF-8, and drops the invisible "BOM" mark some Windows editors add
    # errors="replace" = a strange byte becomes "�" instead of crashing
    text = file_bytes.decode("utf-8-sig", errors="replace")
    if not text.strip():
        return []
    return [Document(page_content=text, metadata={"file_name": file_name})]


# NEW
def load_file(file_bytes: bytes, file_name: str) -> list[Document]:
    """Pick the right loader from the file extension."""
    extension = Path(file_name).suffix.lower().lstrip(".")  # "Notes.TXT" → "txt"
    if extension == "pdf":
        return load_pdf(file_bytes, file_name)
    if extension in ("txt", "md"):
        return load_text(file_bytes, file_name)
    raise ValueError(f"Unsupported file type: .{extension}")


# ---------------- Ingest (called by app.py on upload) ----------------
def ingest_file(file_bytes: bytes, file_name: str, thread_id: str) -> int:
    """Load, split, label with thread_id, embed and save. Returns the number of chunks."""
    docs = load_file(file_bytes, file_name)  # NEW: was load_pdf_bytes
    if not docs:
        raise ValueError("No text found in this file (a PDF may be a scanned image).")

    chunks = splitter.split_documents(docs)
    for chunk in chunks:
        chunk.metadata["thread_id"] = thread_id  # ← the label that keeps chats separate

    # same file uploaded again in this chat → delete its old chunks first (no duplicates)
    old = vector_store.get(
        where={"$and": [{"thread_id": thread_id}, {"file_name": file_name}]}
    )
    if old["ids"]:
        vector_store.delete(ids=old["ids"])

    vector_store.add_documents(chunks)  # embeds every chunk (API calls) + saves
    return len(chunks)


def get_thread_files(thread_id: str) -> list[str]:
    """File names uploaded in this chat (shown in the sidebar)."""
    data = vector_store.get(where={"thread_id": thread_id}, include=["metadatas"])
    return sorted({m["file_name"] for m in data["metadatas"]})


# ---------------- Tool (called by the model) ----------------
def _source(doc: Document) -> str:
    """NEW: '[report.pdf, page 3]' for PDFs, '[notes.txt]' for text files."""
    page = doc.metadata.get("page")  # .get → None if there is no page (text files)
    if page:
        return f"[{doc.metadata['file_name']}, page {page}]"
    return f"[{doc.metadata['file_name']}]"


@tool
def search_uploaded_document(query: str, config: RunnableConfig) -> str:
    """Search the file(s) the user uploaded in this chat (PDF, TXT or MD).
    Use it for any question about 'the document', 'the file', 'the PDF', or its content."""
    thread_id = config["configurable"][
        "thread_id"
    ]  # the SAME id the app passes in config
    docs = vector_store.similarity_search(
        query, k=SEARCH_K, filter={"thread_id": thread_id}
    )
    if not docs:
        return "No uploaded file in this chat. Ask the user to upload one first."
    return "\n\n".join(f"{_source(d)}\n{d.page_content}" for d in docs)
