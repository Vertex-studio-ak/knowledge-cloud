"""Central configuration. All tunables live here."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Database -------------------------------------------------------------
PGPORT = os.environ.get("KC_PGPORT", "5433")
PGHOST = os.environ.get("KC_PGHOST", "/tmp")          # unix socket dir in sandbox
PGUSER = os.environ.get("KC_PGUSER", "agent")
PGDATABASE = os.environ.get("KC_PGDATABASE", "knowledge_cloud")
DATABASE_URL = os.environ.get(
    "DATABASE_URL",
    f"postgresql+psycopg://{PGUSER}@/{PGDATABASE}?host={PGHOST}&port={PGPORT}",
)

# --- Auth -----------------------------------------------------------------
SECRET_KEY = os.environ.get("KC_SECRET_KEY", "dev-secret-change-me-in-production")
JWT_ALG = "HS256"
SESSION_COOKIE = "kc_session"
SESSION_TTL_HOURS = 24 * 7

# --- Storage / quota ------------------------------------------------------
STORAGE_DIR = Path(os.environ.get("KC_STORAGE_DIR", BASE_DIR / "storage"))
FREE_TIER_BYTES = 1_610_612_736          # 1.5 GiB  (1.5 * 1024^3)
PLAN_LIMITS = {
    "free": FREE_TIER_BYTES,
    "pro": 15 * 1024 ** 3,               # hook for future paid tiers
    "team": 100 * 1024 ** 3,
}
ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf", ".docx"}
MAX_UPLOAD_BYTES = 50 * 1024 * 1024      # per-file guard

# --- Embeddings -----------------------------------------------------------
MODEL_DIR = Path(os.environ.get("KC_MODEL_DIR", BASE_DIR / "models"))
ONNX_MODEL_PATH = MODEL_DIR / "e5_small.onnx"
TOKENIZER_PATH = MODEL_DIR / "e5_tokenizer.json"
EMBED_DIM = 384
EMBED_MAX_TOKENS = 512
# e5 models require these prefixes; retrieval quality drops sharply without them.
EMBED_QUERY_PREFIX = "query: "
EMBED_PASSAGE_PREFIX = "passage: "

# --- Chunking -------------------------------------------------------------
CHUNK_TARGET_TOKENS = 220
CHUNK_OVERLAP_TOKENS = 40
# Paragraphs below this size are merged with neighbours so we never emit
# 5-token chunks that embed poorly; above it they stay separate for precision.
CHUNK_MIN_TOKENS = 12

# --- Retrieval ------------------------------------------------------------
DEFAULT_TOP_K = 5
MAX_TOP_K = 50

APP_NAME = "Knowledge Cloud"
API_PREFIX = "/api/v1"
