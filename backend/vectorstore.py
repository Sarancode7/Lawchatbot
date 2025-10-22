from langchain_chroma import Chroma
from langchain_huggingface import HuggingFaceEmbeddings
from config import DB_DIR, EMBEDDING_MODEL
import logging

logger = logging.getLogger(__name__)

# Initialize embedding model with optimal settings
embedding_model = HuggingFaceEmbeddings(
    model_name=EMBEDDING_MODEL,
    model_kwargs={
        'device': 'cpu',
        'trust_remote_code': True
    },
    encode_kwargs={
        'normalize_embeddings': True,  # Critical for better similarity
        'batch_size': 32
    }
)

# Load Chroma vectorstore
vectorstore = Chroma(
    persist_directory=DB_DIR,
    embedding_function=embedding_model,
    collection_metadata={"hnsw:space": "cosine"}  # Use cosine similarity
)

# Log collection info
try:
    collection = vectorstore._collection
    doc_count = collection.count()
    logger.info(f"✓ Vectorstore loaded: {doc_count} documents")
    
    # Try to peek at a sample document to verify structure
    if doc_count > 0:
        sample = collection.peek(limit=1)
        if sample and 'documents' in sample and sample['documents']:
            logger.info(f"✓ Sample content preview: {sample['documents'][0][:100]}...")
except Exception as e:
    logger.warning(f"Could not retrieve vectorstore stats: {e}")

# Create retriever with better search parameters
retriever = vectorstore.as_retriever(
    search_type="similarity",
    search_kwargs={"k": 5}  # Increased to get more relevant documents
)

logger.info("✓ Vectorstore and retriever initialized successfully")