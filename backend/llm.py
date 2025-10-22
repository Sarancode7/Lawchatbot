import os
from langchain_groq import ChatGroq
from config import MODEL_NAME

llm = ChatGroq(
    model=MODEL_NAME,
    temperature=0,
    api_key=os.environ["GROQ_API_KEY"]
)
