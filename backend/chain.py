"""
Enhanced QA Chain with Smart Law-Type Filtering and Section Detection
Supports: IPC, CrPC, Constitution, BNS
"""

from langchain.chains import ConversationalRetrievalChain
from langchain.memory import ConversationBufferWindowMemory
from langchain.prompts import PromptTemplate
from llm import llm
from vectorstore import retriever, vectorstore
from prompt import qa_prompt
import logging
import re

logger = logging.getLogger(__name__)

# ==================== SECTION NUMBER EXTRACTION ====================

def extract_section_number(question: str) -> str:
    """
    Extract exact section/article number from question
    Examples: "420", "Section 420", "IPC 420", "Article 21"
    """
    question_lower = question.lower()
    
    # Patterns for section numbers
    patterns = [
        r'section\s+(\d+[a-z]?)',      # "section 420", "section 302A"
        r'ipc\s+(\d+[a-z]?)',           # "ipc 420"
        r'crpc\s+(\d+[a-z]?)',          # "crpc 154"
        r'bns\s+(\d+[a-z]?)',           # "bns 1"
        r'(\d+[a-z]?)\s+ipc',           # "420 ipc"
        r'(\d+[a-z]?)\s+crpc',          # "154 crpc"
        r'article\s+(\d+[a-z]?)',       # "article 21"
        r'\b(\d{1,3}[a-z]?)\b',         # standalone number "420"
    ]
    
    for pattern in patterns:
        match = re.search(pattern, question_lower)
        if match:
            section_num = match.group(1)
            logger.info(f"🔢 Extracted section number: {section_num}")
            return section_num
    
    return None

# ==================== LAW TYPE DETECTION ====================

def get_law_type_from_question(question: str) -> str:
    """
    Detect which law the user is asking about
    Returns: 'IPC', 'CrPC', 'Constitution', 'BNS', or None
    """
    question_lower = question.lower()
    
    # Explicit law mentions
    if 'bns' in question_lower or 'bharatiya nyaya sanhita' in question_lower:
        return 'BNS'
    elif 'ipc' in question_lower or 'indian penal code' in question_lower:
        return 'IPC'
    elif 'crpc' in question_lower or 'cr.p.c' in question_lower or 'criminal procedure' in question_lower:
        return 'CrPC'
    elif 'constitution' in question_lower or 'article' in question_lower:
        return 'Constitution'
    
    # Pattern-based detection
    if re.search(r'article\s+\d+', question_lower):
        return 'Constitution'
    elif re.search(r'section\s+\d+', question_lower):
        # Default to IPC for plain "Section X" (most common)
        return 'IPC'
    
    return None

# ==================== ENHANCED RETRIEVER ====================

def get_filtered_retriever(question: str):
    """
    Get retriever with smart filtering based on:
    1. Law type (IPC/CrPC/Constitution/BNS)
    2. Section number extraction for better relevance
    """
    law_type = get_law_type_from_question(question)
    section_num = extract_section_number(question)
    
    # Build enhanced query
    enhanced_query = question
    if section_num and law_type:
        # Boost query with explicit section reference
        enhanced_query = f"Section {section_num} {law_type} {question}"
        logger.info(f"🔍 Enhanced query: Section {section_num} of {law_type}")
    elif section_num:
        enhanced_query = f"Section {section_num} {question}"
    
    # Configure retriever with filtering
    search_kwargs = {
        "k": 8,  # Retrieve more documents for better coverage
    }
    
    if law_type:
        search_kwargs["filter"] = {"law_type": law_type}
        logger.info(f"⚖️ Filtering for law type: {law_type}")
    else:
        logger.info(f"🔍 No specific law type - searching all laws")
    
    return vectorstore.as_retriever(
        search_type="similarity",
        search_kwargs=search_kwargs
    )

# ==================== MEMORY ====================

memory = ConversationBufferWindowMemory(
    k=5,
    memory_key="chat_history",
    return_messages=True,
    output_key="answer"
)

# ==================== PROMPTS ====================

def get_standalone_question_prompt():
    """Prompt for rephrasing follow-up questions"""
    return PromptTemplate(
        input_variables=["chat_history", "question"],
        template="""Given the conversation and a follow-up question, rephrase it to be a standalone question.
Include any section numbers or law types mentioned.

Chat History:
{chat_history}

Follow Up Question: {question}

Standalone question:"""
    )

# ==================== DYNAMIC QA CHAIN ====================

def create_qa_chain(question: str):
    """
    Create QA chain with dynamic retriever based on question
    This ensures proper law-type filtering and section detection
    """
    filtered_retriever = get_filtered_retriever(question)
    
    chain = ConversationalRetrievalChain.from_llm(
        llm=llm,
        retriever=filtered_retriever,
        memory=memory,
        return_source_documents=True,
        combine_docs_chain_kwargs={"prompt": qa_prompt},
        condense_question_prompt=get_standalone_question_prompt(),
        verbose=True
    )
    
    return chain

# ==================== DEFAULT CHAIN (Backward Compatibility) ====================

qa_chain = ConversationalRetrievalChain.from_llm(
    llm=llm,
    retriever=retriever,
    memory=memory,
    return_source_documents=True,
    combine_docs_chain_kwargs={"prompt": qa_prompt},
    condense_question_prompt=get_standalone_question_prompt(),
    verbose=True
)

# ==================== EXPORT ====================

__all__ = [
    'qa_chain',
    'create_qa_chain',
    'get_law_type_from_question',
    'extract_section_number',
    'memory'
]
