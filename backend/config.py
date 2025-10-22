import os
from dotenv import load_dotenv
load_dotenv()

# Load environment variables
GROQ_API_KEY =os.environ.get("GROQ_API_KEY")

DB_DIR = "./chroma_db"   # Path to Chroma DB
MODEL_NAME = "llama-3.3-70b-versatile"
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
