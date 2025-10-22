from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from typing import List, Dict, Optional
import logging
from datetime import datetime
from collections import OrderedDict
from threading import Lock

# Import services
from chain import qa_chain
from services.translator import translator_service
from services.pdf_processor import pdf_processor
from services.voice_service import voice_service
from llm import llm
from chain import create_qa_chain
from services.document_drafter import document_drafter
# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# =============================================================================
# FASTAPI APP INITIALIZATION
# =============================================================================
app = FastAPI(
    title="Indian Legal Assistant API",
    description="AI-powered legal guidance with multilingual support, FIR analysis, and voice support",
    version="1.0.0"
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# =============================================================================
# GLOBAL STORAGE AND CONFIGURATION
# =============================================================================
fir_sessions = {}
drafting_sessions = {}  # {session_id: {"document_type": str, "awaiting_info": bool}}
audio_storage = OrderedDict()  # {audio_id: {"data": bytes, "timestamp": datetime}}
audio_storage_lock = Lock()
MAX_AUDIO_STORAGE = 50  # Keep only last 50 audio responses
AUDIO_EXPIRY_MINUTES = 30  # Auto-delete after 30 minutes

# =============================================================================
# PYDANTIC MODELS
# =============================================================================
class ChatRequest(BaseModel):
    question: str
    session_id: str = "default"

class ChatResponse(BaseModel):
    answer: str
    sources: List[Dict]
    detected_language: str
    translation_info: Optional[Dict] = None
    fir_context: Optional[bool] = False

class FIRUploadResponse(BaseModel):
    status: str
    message: str
    fir_detected: bool
    fir_summary: Optional[str] = None
    extracted_details: Optional[Dict] = None
    session_id: str

class TranslationStatsResponse(BaseModel):
    cached_translations: int
    supported_languages: Dict[str, str]

class TTSRequest(BaseModel):
    text: str
    language: str = "en"
class DocumentDraftRequest(BaseModel):
    description: str
    session_id: str = "default"

class DocumentDraftResponse(BaseModel):
    success: bool
    document_type: Optional[str] = None
    category: Optional[str] = None
    document: Optional[str] = None
    message: Optional[str] = None
    needs_more_info: Optional[bool] = False
    disclaimer: Optional[str] = None
# =============================================================================
# HELPER FUNCTIONS
# =============================================================================
def cleanup_old_audio():
    """Remove expired audio responses and maintain storage limits"""
    with audio_storage_lock:
        current_time = datetime.now()
        
        # Remove expired audio
        expired_ids = [
            audio_id for audio_id, data in audio_storage.items()
            if (current_time - data["timestamp"]).total_seconds() > AUDIO_EXPIRY_MINUTES * 60
        ]
        for audio_id in expired_ids:
            del audio_storage[audio_id]
            logger.info(f"🗑️ Cleaned up expired audio: {audio_id}")
        
        # Maintain size limit
        while len(audio_storage) > MAX_AUDIO_STORAGE:
            audio_storage.popitem(last=False)
            logger.info("🗑️ Removed oldest audio to maintain storage limit")

def store_audio(session_id: str, audio_data: bytes) -> str:
    """Store audio response and return its ID"""
    cleanup_old_audio()
    audio_id = f"{session_id}_{int(datetime.now().timestamp() * 1000)}"
    
    with audio_storage_lock:
        audio_storage[audio_id] = {
            "data": audio_data,
            "timestamp": datetime.now()
        }
    
    logger.info(f"💾 Stored audio: {audio_id}, size: {len(audio_data)} bytes")
    return audio_id

def process_sources(source_documents: List) -> List[Dict]:
    """Process and format source documents"""
    sources = []
    for doc in source_documents[:2]:  # Limit to 2 sources
        if hasattr(doc, 'metadata') and doc.metadata:
            truncated_content = (
                doc.page_content[:200] + "..." 
                if len(doc.page_content) > 200 
                else doc.page_content
            )
            
            source_info = {
                "file": doc.metadata.get('source', 'Unknown'),
                "page": doc.metadata.get('page', 'N/A'),
                "preview": truncated_content
            }
            sources.append(source_info)
    
    return sources

def generate_fir_summary(fir_text: str, fir_details: Dict, output_language: str = "en") -> str:
    """
    Generate FIR summary with language preference
    
    Args:
        fir_text: Full extracted FIR text
        fir_details: Extracted structured details
        output_language: Desired output language (en/hi/ta)
    """
    if not isinstance(fir_text, str):
        fir_text = str(fir_text)
    
    if not isinstance(fir_details, dict):
        logger.error(f"fir_details is not a dict: {type(fir_details)}")
        fir_details = {}
    
    # Extract sections
    sections = fir_details.get("sections", "")
    if not isinstance(sections, str):
        sections = str(sections) if sections else ""
    
    # Use MORE text - 8000 chars instead of 2000
    fir_sample = fir_text[:8000] if len(fir_text) > 8000 else fir_text
    
    # Language instruction
    lang_instruction = ""
    if output_language == "hi":
        lang_instruction = "Write the summary in HINDI language. Translate all English text to Hindi."
    elif output_language == "ta":
        lang_instruction = "Write the summary in TAMIL language. Translate all English text to Tamil."
    else:
        lang_instruction = "Write the summary in ENGLISH language. Translate any Hindi/Marathi/Tamil text to English."
    
    prompt = f"""You are analyzing an FIR (First Information Report) for a common citizen.

{lang_instruction}

EXTRACTED INFORMATION:
- FIR Number: {fir_details.get("fir_number", "Not found")}
- Police Station: {fir_details.get("police_station", "Not found")}
- District: {fir_details.get("district", "Not found")}
- Date Filed: {fir_details.get("date", "Not found")}
- Time: {fir_details.get("time", "Not mentioned")}
- Complainant: {fir_details.get("complainant", "Not clearly mentioned")}
- Accused: {fir_details.get("accused", "Not clearly mentioned")}
- Legal Sections: {sections}
- Acts: {fir_details.get("acts", "Not mentioned")}

FIR FULL TEXT (First 8000 characters - CAREFULLY READ ALL DETAILS):
{fir_sample}

INSTRUCTIONS:
Read the FULL TEXT above carefully. It contains names, details, and incident description in Hindi/Marathi/English mixed format.

CREATE A DETAILED SUMMARY WITH THESE 5 SECTIONS:

WHAT HAPPENED
Write 3-4 sentences. If this is a corruption case, theft, assault, land dispute, or any specific crime, CLEARLY STATE IT with full details. Include amounts (like Rs. 1500 bribe), locations (like Tahsil Office), and purpose (like land records). Be very specific about what actually happened.

PEOPLE INVOLVED
List FULL details:
- Complainant: Full name, age, occupation, address, mobile (if available in text)
- Accused: Full name, age, occupation/designation, address (if available in text)

If names are in Devanagari script, include both the original script AND English transliteration.

LEGAL SECTIONS APPLIED
For each section, explain in simple language:
- Section X of [Act Name]: What it means and maximum punishment

IMPORTANT DATES
- Incident Date and Time: [Be specific]
- FIR Filed: [Date and time]
- Complaint Received: [If different from FIR date]

WHAT HAPPENS NEXT
Write 4-5 actionable bullet points:
- What investigation will happen
- What complainant should do
- Important timeframes
- When to get legal help
- Special notes (like: this is Anti-Corruption Bureau case, may take 6-12 months)

CRITICAL RULES:
1. Use ACTUAL names from the text - don't say "not mentioned" if they're in Hindi/Marathi
2. Include ACTUAL amounts, dates, places from the text
3. Translate Hindi/Marathi content to understand the incident properly
4. If it's a corruption/bribery case involving government employee, clearly mention it
5. Keep language simple and clear
6. NO markdown symbols like **, ###, 🔹
7. Write in plain paragraphs"""
    
    try:
        response = llm.invoke(prompt)
        result = response.content if hasattr(response, 'content') else str(response)
        
        # If output language is not English, translate
        if output_language != "en":
            result = translator_service.translate_from_english(result, output_language)
        
        return str(result)
    except Exception as e:
        logger.error(f"Error generating FIR summary: {e}")
        return f"""Error generating summary. Basic Information:

FIR Number: {fir_details.get('fir_number', 'Not found')}
Police Station: {fir_details.get('police_station', 'Not found')}
Date: {fir_details.get('date', 'Not found')}
Sections: {sections}

Please review the full document for complete details."""



def format_for_voice(text: str) -> str:
    """
    Quick format for better voice synthesis - removes special chars
    """
    # Remove section headers for smoother voice flow
    voice_text = text.replace("APPLICABLE LAWS", "The applicable laws are:")
    voice_text = voice_text.replace("EXPLANATION", "Here's the explanation:")
    voice_text = voice_text.replace("PENALTIES", "The penalties are:")
    voice_text = voice_text.replace("LEGAL REMEDIES", "Your legal remedies are:")
    voice_text = voice_text.replace("NEXT STEPS", "Here are your next steps:")
    voice_text = voice_text.replace("IMPORTANT NOTES", "Important notes:")
    
    # Clean up formatting
    voice_text = voice_text.replace("\n-", ".")
    voice_text = voice_text.replace("- ", "")
    
    return voice_text

# =============================================================================
# API ENDPOINTS
# =============================================================================

# Health Check Endpoints
@app.get("/")
def root():
    """Root endpoint"""
    return {"message": "Indian Legal Assistant API is running"}

@app.get("/health")
def health_check():
    """API health check"""
    return {
        "status": "healthy",
        "service": "Legal Assistant API with Voice Support",
        "version": "1.0.0",
        "active_fir_sessions": len(fir_sessions),
        "features": ["chat", "translation", "fir_analysis", "voice_input", "voice_output"]
    }

# Chat Endpoint
@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):
    """
    Main chat endpoint with:
    - Smart law-type detection
    - Section number extraction
    - Automatic translation
    - FIR context awareness
    - SMART DOCUMENT DRAFTING with SESSION MEMORY
    """
    try:
        question = request.question.strip()
        if not question:
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        
        logger.info(f"📩 Question: {question[:100]}...")
        
        # Auto-translate to English first
        english_question, detected_language = translator_service.auto_translate_to_english(question)
        logger.info(f"🌐 Language: {detected_language} | English: {english_question}")
        
        # ============ CHECK IF USER IS IN DRAFTING SESSION ============
        drafting_session = drafting_sessions.get(request.session_id)
        
        if drafting_session and drafting_session.get('awaiting_info'):
            # User is continuing a drafting request - try to draft with new info
            logger.info(f"📄 Continuing drafting session for: {drafting_session.get('document_type')}")
            
            try:
                from services.document_drafter import document_drafter
                
                # Combine original request with new info
                full_description = f"{drafting_session.get('original_request', '')} {english_question}"
                
                # Generate document with combined info
                draft_result = document_drafter.draft_document(full_description)
                
                if draft_result.get('success'):
                    # Clear drafting session
                    del drafting_sessions[request.session_id]
                    
                    document_type = draft_result.get('document_type', 'Document').replace('_', ' ').title()
                    document_text = draft_result.get('document')
                    disclaimer = draft_result.get('disclaimer', '')
                    
                    formatted_response = f"""📄 **{document_type.upper()} - DRAFT GENERATED**

{document_text}

---

⚠️ **IMPORTANT DISCLAIMER**
{disclaimer}

---

💡 **NEXT STEPS:**
1. Review the draft carefully
2. Fill in any placeholders marked with [BRACKETS]
3. Consult a qualified lawyer before filing
4. Make necessary modifications based on your specific case

📋 You can copy this draft and modify as needed."""

                    if detected_language != "en":
                        translated_response = translator_service.translate_from_english(
                            formatted_response, detected_language
                        )
                        final_response = translator_service.preserve_legal_terms(
                            translated_response, formatted_response
                        )
                    else:
                        final_response = formatted_response
                    
                    logger.info(f"✅ Document generated: {document_type}")
                    
                    return ChatResponse(
                        answer=final_response,
                        sources=[],
                        detected_language=detected_language,
                        translation_info=None,
                        fir_context=False
                    )
                
                elif draft_result.get('needs_more_info'):
                    # Still needs more info - keep session active
                    error_message = draft_result.get('message', '')
                    
                    if detected_language != "en":
                        error_message = translator_service.translate_from_english(
                            error_message, detected_language
                        )
                    
                    return ChatResponse(
                        answer=error_message,
                        sources=[],
                        detected_language=detected_language,
                        translation_info=None,
                        fir_context=False
                    )
                
            except Exception as e:
                logger.error(f"Error in drafting continuation: {e}")
                # Clear session and fall through to regular advice
                if request.session_id in drafting_sessions:
                    del drafting_sessions[request.session_id]
        
        # ============ DETECT NEW DRAFTING REQUEST ============
        drafting_keywords = ["draft", "create", "make", "write", "generate", "prepare", "need"]
        document_keywords = [
            "fir", "complaint", "notice", "petition", "application", "affidavit",
            "deed", "agreement", "contract", "bail", "divorce", "plaint",
            "vakalatnama", "undertaking", "poa", "power of attorney", "eviction"
        ]
        
        question_lower = english_question.lower()
        
        has_drafting_keyword = any(keyword in question_lower for keyword in drafting_keywords)
        has_document_keyword = any(keyword in question_lower for keyword in document_keywords)
        
        strong_draft_patterns = [
            "draft a", "draft an", "create a", "create an",
            "write a", "write an", "generate a", "make a",
            "i need a", "i need an", "prepare a", "need legal notice"
        ]
        strong_draft_intent = any(pattern in question_lower for pattern in strong_draft_patterns)
        
        wants_document_draft = (has_drafting_keyword and has_document_keyword) or strong_draft_intent
        
        if wants_document_draft:
            logger.info(f"📄 New document drafting request detected!")
            
            try:
                from services.document_drafter import document_drafter
                
                draft_result = document_drafter.draft_document(english_question)
                
                if draft_result.get('success'):
                    # Clear any existing session
                    if request.session_id in drafting_sessions:
                        del drafting_sessions[request.session_id]
                    
                    document_type = draft_result.get('document_type', 'Document').replace('_', ' ').title()
                    document_text = draft_result.get('document')
                    disclaimer = draft_result.get('disclaimer', '')
                    
                    formatted_response = f"""📄 **{document_type.upper()} - DRAFT GENERATED**

{document_text}

---

⚠️ **IMPORTANT DISCLAIMER**
{disclaimer}

---

💡 **NEXT STEPS:**
1. Review the draft carefully
2. Fill in any placeholders marked with [BRACKETS]
3. Consult a qualified lawyer before filing

📋 You can copy this draft and modify as needed."""

                    if detected_language != "en":
                        translated_response = translator_service.translate_from_english(
                            formatted_response, detected_language
                        )
                        final_response = translator_service.preserve_legal_terms(
                            translated_response, formatted_response
                        )
                    else:
                        final_response = formatted_response
                    
                    logger.info(f"✅ Document generated: {document_type}")
                    
                    return ChatResponse(
                        answer=final_response,
                        sources=[],
                        detected_language=detected_language,
                        translation_info=None,
                        fir_context=False
                    )
                
                elif draft_result.get('needs_more_info'):
                    # Store session to remember drafting intent
                    drafting_sessions[request.session_id] = {
                        "document_type": draft_result.get('document_type', 'unknown'),
                        "category": draft_result.get('category', 'general'),
                        "awaiting_info": True,
                        "original_request": english_question
                    }
                    
                    error_message = draft_result.get('message', '')
                    error_message += "\n\n📝 **Please provide these details in your next message and I'll generate the draft immediately.**"
                    
                    if detected_language != "en":
                        error_message = translator_service.translate_from_english(
                            error_message, detected_language
                        )
                    
                    logger.info(f"📝 Awaiting more info for {draft_result.get('document_type')}")
                    
                    return ChatResponse(
                        answer=error_message,
                        sources=[],
                        detected_language=detected_language,
                        translation_info=None,
                        fir_context=False
                    )
                    
            except ImportError:
                logger.warning("⚠️ Document drafter not available")
            except Exception as e:
                logger.error(f"❌ Error in document drafting: {str(e)}")
        
        # ============ REGULAR LEGAL ADVICE ============
        
        # Check for FIR context
        fir_context = fir_sessions.get(request.session_id)
        has_fir_context = fir_context is not None
        
        # Detect law type and section number
        from chain import get_law_type_from_question, extract_section_number
        law_type = get_law_type_from_question(english_question)
        section_num = extract_section_number(english_question)
        
        logger.info(f"⚖️ Law: {law_type or 'General'} | Section: {section_num or 'N/A'}")
        
        # Build query with FIR context if available
        final_query = english_question
        if has_fir_context:
            logger.info(f"📄 FIR context active for session: {request.session_id}")
            fir_summary = fir_context.get('summary', '')[:500]
            final_query = f"""User has an FIR uploaded.

FIR Details:
- Number: {fir_context['details'].get('fir_number', 'Unknown')}
- Police Station: {fir_context['details'].get('police_station', 'Unknown')}
- Sections: {fir_context['details'].get('sections', 'Unknown')}

Summary: {fir_summary}

User Question: {english_question}"""
        
        # Create dynamic QA chain with smart filtering
        from chain import create_qa_chain
        qa_chain_dynamic = create_qa_chain(english_question)
        
        # Get response
        logger.info(f"🔍 Querying with dynamic chain...")
        result = qa_chain_dynamic.invoke({"question": final_query})
        english_response = result.get("answer", "No response generated")
        
        # Log sources
        source_docs = result.get("source_documents", [])
        logger.info(f"📚 Retrieved {len(source_docs)} source documents")
        
        if source_docs:
            matching_count = 0
            for i, doc in enumerate(source_docs[:5], 1):
                doc_law = doc.metadata.get('law_type', 'Unknown')
                doc_section = doc.metadata.get('section', doc.metadata.get('article', 'N/A'))
                source = doc.metadata.get('source', 'Unknown')
                
                logger.info(f"  Source {i}: {doc_law} | {source} | Section {doc_section}")
                
                # Check if it matches what user asked for
                if law_type and doc_law == law_type:
                    matching_count += 1
                if section_num and str(doc_section) == str(section_num):
                    logger.info(f"    ✅ EXACT MATCH: Section {section_num}")
            
            logger.info(f"✓ {matching_count}/{len(source_docs)} sources match law type: {law_type or 'any'}")
            
            # Warn if no exact section match
            if section_num and not any(str(doc.metadata.get('section', '')) == str(section_num) for doc in source_docs):
                logger.warning(f"⚠️ Section {section_num} not found in retrieved docs!")
        
        # Translate response back
        if detected_language != "en":
            logger.info(f"🌐 Translating response to: {detected_language}")
            translated_response = translator_service.translate_from_english(
                english_response, detected_language
            )
            final_response = translator_service.preserve_legal_terms(
                translated_response, english_response
            )
        else:
            final_response = english_response
        
        # Process sources for frontend
        sources = process_sources(source_docs)
        
        # Translation info
        translation_info = None
        if detected_language != "en":
            translation_info = {
                "original_question": question,
                "english_question": english_question[:200],
                "english_response": english_response[:200]
            }
        
        logger.info(f"✅ Response: {len(final_response)} characters")
        
        return ChatResponse(
            answer=final_response,
            sources=sources,
            detected_language=detected_language,
            translation_info=translation_info,
            fir_context=has_fir_context
        )
        
    except Exception as e:
        logger.error(f"❌ Error: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
    
def get_law_type_from_question(question: str) -> str:
    """
    Detect which law type the user is asking about
    Returns: 'IPC', 'CrPC', 'Constitution', 'BNS', or None
    """
    import re
    question_lower = question.lower()
    
    # Direct mentions
    if 'ipc' in question_lower or 'indian penal code' in question_lower:
        return 'IPC'
    elif 'crpc' in question_lower or 'criminal procedure' in question_lower or 'cr.p.c' in question_lower:
        return 'CrPC'
    elif 'constitution' in question_lower or 'article' in question_lower:
        return 'Constitution'
    elif 'bns' in question_lower or 'bharatiya nyaya sanhita' in question_lower:
        return 'BNS'
    
    # Check for section pattern
    if re.search(r'section\s+\d+', question_lower):
        # Default: plain "Section X" usually means IPC
        return 'IPC'
    
    return None


def validate_section_exists(question: str) -> tuple:
    """
    Validate if section number in question actually exists
    Returns: (is_valid: bool, message: str)
    """
    import re
    
    # Extract section pattern like "Section 471(A)"
    section_pattern = r'Section\s+(\d+)\s*\(?([A-Z]+)?\)?'
    match = re.search(section_pattern, question, re.IGNORECASE)
    
    if match:
        section_num = match.group(1)
        subsection = match.group(2) if match.group(2) else None
        
        # Known invalid sections (add more as you discover them)
        invalid_ipc_subsections = {
            "471": ["A", "B", "C", "D", "E"],  # IPC 471 has no subsections
            "302": ["A", "B"],  # IPC 302 has no subsections
        }
        
        # Check if this is a known invalid subsection
        if section_num in invalid_ipc_subsections and subsection:
            if subsection in invalid_ipc_subsections[section_num]:
                correct_section = section_num
                return False, f"""Section {section_num}({subsection}) does not exist in the Indian Penal Code.

The correct section is:
- Section {correct_section} IPC (without subsection {subsection})

This section deals with using as genuine a forged document. Please ask about Section {correct_section} IPC for accurate information."""
    
    # Section appears valid or couldn't determine
    return True, ""

# FIR Upload Endpoint
@app.post("/upload-fir", response_model=FIRUploadResponse)
async def upload_fir(
    file: UploadFile = File(...), 
    session_id: str = "default",
    language: str = "en"  # ← ADDED: Language parameter (en/hi/ta)
):
    """
    Upload and analyze FIR document with quality checks and language preference
    Supports: English, Hindi, Tamil
    """
    try:
        # Validate filename
        filename = file.filename
        if isinstance(filename, tuple):
            filename = filename[0] if filename else "unknown.pdf"
        
        filename_str = str(filename).lower()
        if not filename_str.endswith('.pdf'):
            raise HTTPException(status_code=400, detail="Only PDF files are supported")
        
        logger.info(f"📄 Processing FIR: {filename_str} for session: {session_id} in language: {language}")
        
        # Read PDF content
        pdf_content = await file.read()
        
        def progress_callback(message):
            logger.info(f"🔍 OCR Progress: {message}")
        
        # Extract text with quality metrics
        result = pdf_processor.extract_text_from_pdf(
            pdf_content, 
            progress_callback=progress_callback
        )
        
        # Handle different return formats
        if isinstance(result, tuple):
            if len(result) == 3:
                extracted_text, used_ocr, quality_metrics = result
            else:
                extracted_text = result[0]
                used_ocr = False
                quality_metrics = {}
        else:
            extracted_text = result
            used_ocr = False
            quality_metrics = {}
        
        # Ensure extracted_text is a string
        extracted_text = str(extracted_text)
        
        logger.info(f"=== EXTRACTED TEXT (first 1000 chars) ===")
        logger.info(extracted_text[:1000])
        logger.info(f"=== TOTAL LENGTH: {len(extracted_text)} characters ===")
        logger.info(f"=== OCR USED: {used_ocr} ===")
        
        if not extracted_text or len(extracted_text.strip()) < 50:
            raise HTTPException(
                status_code=400, 
                detail="Could not extract meaningful text from PDF. The file may be corrupted or empty."
            )
        
        # Detect if it's an FIR
        is_fir = pdf_processor.is_fir_document(extracted_text)
        logger.info(f"✅ FIR Detection Result: {is_fir}")
        
        if not is_fir:
            return FIRUploadResponse(
                status="warning",
                message="This doesn't appear to be an FIR document. Please upload a valid FIR PDF.",
                fir_detected=False,
                session_id=session_id
            )
        
        # Extract FIR details
        logger.info("🔎 Extracting FIR details...")
        fir_details = pdf_processor.extract_fir_details(extracted_text)
        logger.info(f"📊 Extracted Details: {fir_details}")
        
        # Validate extraction
        validation = pdf_processor.validate_fir_extraction(extracted_text, fir_details)
        logger.info(f"✓ Validation: {validation}")
        
        # Generate summary WITH language preference
        try:
            logger.info(f"📝 Generating FIR summary in language: {language}")
            fir_summary = generate_fir_summary(
                extracted_text, 
                fir_details,
                output_language=language  # ← USE LANGUAGE PARAMETER
            )
            logger.info(f"✓ Summary generated: {len(fir_summary)} characters")
        except Exception as summary_error:
            logger.error(f"❌ Error generating summary: {str(summary_error)}", exc_info=True)
            # Fallback to basic summary in requested language
            if language == "hi":
                fir_summary = f"""एफआईआर सारांश:

एफआईआर नंबर: {fir_details.get('fir_number', 'नहीं मिला')}
पुलिस स्टेशन: {fir_details.get('police_station', 'नहीं मिला')}
तारीख: {fir_details.get('date', 'नहीं मिला')}
धाराएं: {fir_details.get('sections', 'नहीं मिला')}

नोट: विस्तृत सारांश उत्पन्न करने में विफल। कृपया एफआईआर दस्तावेज़ को मैन्युअल रूप से देखें।"""
            elif language == "ta":
                fir_summary = f"""FIR சுருக்கம்:

FIR எண்: {fir_details.get('fir_number', 'கிடைக்கவில்லை')}
காவல் நிலையம்: {fir_details.get('police_station', 'கிடைக்கவில்லை')}
தேதி: {fir_details.get('date', 'கிடைக்கவில்லை')}
பிரிவுகள்: {fir_details.get('sections', 'கிடைக்கவில்லை')}

குறிப்பு: விரிவான சுருக்கம் உருவாக்க முடியவில்லை। FIR ஆவணத்தை கைமுறையாக பார்க்கவும்."""
            else:  # English
                fir_summary = f"""FIR Summary:

FIR Number: {fir_details.get('fir_number', 'Not found')}
Police Station: {fir_details.get('police_station', 'Not found')}
District: {fir_details.get('district', 'Not found')}
Date: {fir_details.get('date', 'Not found')}
Sections: {fir_details.get('sections', 'Not found')}

Note: Detailed summary generation failed. Please review the FIR document manually."""
        
        # Add quality warnings in appropriate language
        quality_warning = ""
        if used_ocr and quality_metrics.get('average_confidence', 100) < 70:
            confidence = quality_metrics['average_confidence']
            low_quality_pages = quality_metrics.get('low_quality_pages', [])
            
            if language == "hi":
                quality_warning = f"\n\n⚠️ नोट: OCR विश्वास स्तर {confidence:.1f}% है। कुछ जानकारी गलत हो सकती है।"
                if low_quality_pages:
                    quality_warning += f" पृष्ठ {', '.join(map(str, low_quality_pages))} में कम गुणवत्ता थी।"
            elif language == "ta":
                quality_warning = f"\n\n⚠️ குறிப்பு: OCR நம்பகத்தன்மை {confidence:.1f}% ஆகும். சில தகவல்கள் தவறாக இருக்கலாம்."
                if low_quality_pages:
                    quality_warning += f" பக்கங்கள் {', '.join(map(str, low_quality_pages))} குறைந்த தரம் கொண்டிருந்தன."
            else:  # English
                quality_warning = f"\n\n⚠️ Note: OCR confidence is {confidence:.1f}%. Some information may be inaccurate."
                if low_quality_pages:
                    quality_warning += f" Pages {', '.join(map(str, low_quality_pages))} had lower quality."
        
        # Add validation warnings
        if validation.get('needs_manual_input'):
            missing = ', '.join(validation['missing_fields'])
            if language == "hi":
                quality_warning += f"\n\n⚠️ महत्वपूर्ण जानकारी गायब है: {missing}। कृपया विवरण सत्यापित करें।"
            elif language == "ta":
                quality_warning += f"\n\n⚠️ முக்கிய தகவல் இல்லை: {missing}. விவரங்களை சரிபார்க்கவும்."
            else:
                quality_warning += f"\n\n⚠️ Missing critical information: {missing}. Please verify details."
        
        fir_summary += quality_warning
        
        # Store in session
        fir_sessions[session_id] = {
            "text": extracted_text,
            "details": fir_details,
            "summary": fir_summary,
            "quality_metrics": quality_metrics,
            "uploaded_at": datetime.now(),
            "filename": filename_str,
            "language": language,  # ← STORE LANGUAGE PREFERENCE
            "used_ocr": used_ocr
        }
        
        logger.info(f"✅ FIR processed successfully for session: {session_id}")
        logger.info(f"📋 Details extracted: FIR#{fir_details.get('fir_number')}, PS: {fir_details.get('police_station')}")
        
        return FIRUploadResponse(
            status="success",
            message=f"FIR analyzed successfully using {'OCR' if used_ocr else 'text extraction'}",
            fir_detected=True,
            fir_summary=fir_summary,
            extracted_details=fir_details,
            session_id=session_id
        )
        
    except HTTPException as he:
        raise he
    except Exception as e:
        logger.error(f"❌ Error processing FIR upload: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=500, 
            detail=f"Failed to process FIR: {str(e)}"
        )

# FIR Status Endpoint
@app.get("/fir-status/{session_id}")
def get_fir_status(session_id: str):
    """Check if FIR is uploaded for this session"""
    if session_id in fir_sessions:
        fir_data = fir_sessions[session_id]
        return {
            "fir_uploaded": True,
            "filename": fir_data.get("filename"),
            "uploaded_at": fir_data.get("uploaded_at"),
            "summary": fir_data.get("summary")
        }
    return {"fir_uploaded": False}

# Voice Endpoints
@app.post("/voice-query")
async def voice_query(
    audio: UploadFile = File(...),
    session_id: str = "default",
    language: str = "en"
):
    """
    Voice input endpoint with complete flow:
    1. Transcribe audio -> 2. Get answer -> 3. Convert to speech
    
    Supports: English (en), Hindi (hi), Tamil (ta)
    """
    try:
        # Validate language
        supported_languages = ['en', 'hi', 'ta']
        if language not in supported_languages:
            raise HTTPException(
                status_code=400, 
                detail=f"Unsupported language. Please use: {', '.join(supported_languages)}"
            )
        
        # Read audio file
        audio_data = await audio.read()
        logger.info(f"📥 Voice query received: {audio.filename}, {len(audio_data)} bytes, language: {language}")
        
        # Validate audio size
        if len(audio_data) < 100:
            raise HTTPException(status_code=400, detail="Audio file is too small. Please record longer.")
        
        if len(audio_data) > 10 * 1024 * 1024:  # 10MB limit
            raise HTTPException(status_code=400, detail="Audio file is too large (max 10MB)")
        
        # Step 1: Speech to Text
        try:
            transcribed_text, detected_lang = voice_service.speech_to_text(audio_data, language)
            logger.info(f"🎤 Transcribed ({detected_lang}): {transcribed_text[:100]}")
        except ValueError as ve:
            raise HTTPException(status_code=400, detail=str(ve))
        except Exception as e:
            logger.error(f"Speech recognition error: {e}")
            raise HTTPException(status_code=500, detail="Failed to process audio")
        
        if not transcribed_text or not transcribed_text.strip():
            raise HTTPException(status_code=400, detail="No speech detected. Please try again.")
        
        # Step 2: Get Answer from RAG Chain
        try:
            result = qa_chain({
                "question": transcribed_text,
                "chat_history": []
            })
            
            answer = result.get("answer", "I couldn't find an answer to your question.")
            sources = result.get("source_documents", [])
            
            # Extract source information
            sources_list = []
            for doc in sources[:3]:  # Limit to top 3 sources
                sources_list.append({
                    "content": doc.page_content[:200],
                    "metadata": doc.metadata
                })
            
            logger.info(f"💬 Answer generated: {answer[:100]}")
            
        except Exception as e:
            logger.error(f"Error getting answer from QA chain: {e}")
            raise HTTPException(status_code=500, detail="Failed to process your question")
        
        # Step 3: Convert Answer to Speech
        audio_url = None
        try:
            response_lang = detected_lang if detected_lang in supported_languages else language
            
            # Format for voice - makes it sound more natural
            voice_optimized_answer = format_for_voice(answer)
            
            audio_response = voice_service.text_to_speech(voice_optimized_answer, response_lang)
            
            audio_id = store_audio(session_id, audio_response)
            audio_url = f"/audio/{audio_id}"
            
            logger.info(f"🔊 Audio response: {audio_url}")
            
        except Exception as e:
            logger.error(f"TTS error: {e}")
            audio_url = None
        
        # Return complete response
        return {
            "question": transcribed_text,
            "answer": answer,
            "detected_language": detected_lang,
            "sources": sources_list,
            "audio_url": audio_url,
            "session_id": session_id
        }
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Unexpected error in voice query: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="An unexpected error occurred")

@app.get("/audio/{audio_id}")
async def get_audio(audio_id: str):
    """Retrieve audio response by ID"""
    try:
        cleanup_old_audio()
        
        with audio_storage_lock:
            if audio_id not in audio_storage:
                raise HTTPException(status_code=404, detail="Audio not found or expired")
            
            audio_data = audio_storage[audio_id]["data"]
        
        logger.info(f"🎵 Serving audio: {audio_id}")
        
        return Response(
            content=audio_data,
            media_type="audio/mpeg",
            headers={
                "Content-Disposition": f"inline; filename=response_{audio_id}.mp3",
                "Cache-Control": "public, max-age=1800",
                "Accept-Ranges": "bytes"
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error serving audio: {e}")
        raise HTTPException(status_code=500, detail="Failed to retrieve audio")

@app.get("/voice/languages")
async def get_voice_languages():
    """Get list of supported languages for voice"""
    return {
        "languages": voice_service.get_supported_languages(),
        "default": "en"
    }

@app.delete("/audio/cleanup")
async def manual_audio_cleanup():
    """Manually trigger audio cleanup (for testing/maintenance)"""
    try:
        initial_count = len(audio_storage)
        cleanup_old_audio()
        final_count = len(audio_storage)
        
        return {
            "status": "success",
            "cleaned": initial_count - final_count,
            "remaining": final_count
        }
    except Exception as e:
        logger.error(f"Error during manual cleanup: {e}")
        raise HTTPException(status_code=500, detail="Cleanup failed")

# Translation Endpoints
@app.get("/translation-stats", response_model=TranslationStatsResponse)
def get_translation_stats():
    """Get translation service statistics"""
    try:
        stats = translator_service.get_cache_stats()
        return TranslationStatsResponse(
            cached_translations=stats["cached_translations"],
            supported_languages=stats["supported_languages"]
        )
    except Exception as e:
        logger.error(f"Error getting translation stats: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to get stats")

@app.get("/supported-languages")
def get_supported_languages():
    """Get list of supported languages"""
    return {
        "languages": translator_service.supported_languages,
        "total": len(translator_service.supported_languages)
    }

# History Management
@app.post("/clear-history")
def clear_history(session_id: str = "default"):
    """Clear conversation history, translation cache, and FIR data for session"""
    try:
        qa_chain.memory.clear()
        translator_service.clear_cache()
        
        # Clear FIR session
        if session_id in fir_sessions:
            del fir_sessions[session_id]
            logger.info(f"Cleared FIR data for session: {session_id}")
        
        logger.info("Cleared conversation history and translation cache")
        return {"message": "History, cache, and FIR data cleared successfully"}
    except Exception as e:
        logger.error(f"Error clearing history: {str(e)}")
        raise HTTPException(status_code=500, detail="Failed to clear history")

# Add this endpoint to your main.py for testing
@app.get("/debug/chromadb")
def debug_chromadb():
    """Debug ChromaDB contents"""
    from vectorstore import vectorstore
    
    # Get collection info
    collection = vectorstore._collection
    count = collection.count()
    
    # Sample query
    test_docs = vectorstore.similarity_search("Section 471 IPC", k=3)
    
    return {
        "total_documents": count,
        "sample_query_results": len(test_docs),
        "sample_docs": [
            {
                "content": doc.page_content[:200],
                "metadata": doc.metadata
            } for doc in test_docs
        ]
    }
@app.post("/draft-document", response_model=DocumentDraftResponse)
def draft_document(request: DocumentDraftRequest):
    """
    Draft legal documents based on user description
    """
    try:
        description = request.description.strip()
        if not description:
            raise HTTPException(status_code=400, detail="Description cannot be empty")
        
        logger.info(f"📝 Document drafting request: {description[:100]}...")
        
        # Generate document
        result = document_drafter.draft_document(description)
        
        return DocumentDraftResponse(**result)
        
    except Exception as e:
        logger.error(f"Error in document drafting: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Error: {str(e)}")
    
@app.post("/clear-drafting-session")
def clear_drafting_session(session_id: str = "default"):
    """Clear drafting session if user wants to start over"""
    if session_id in drafting_sessions:
        del drafting_sessions[session_id]
        return {"message": "Drafting session cleared"}
    return {"message": "No active drafting session"}

# =============================================================================
# APPLICATION RUNNER
# =============================================================================
if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app, 
        host="127.0.0.1", 
        port=8000,
        log_level="info"
    )