"""
Legal Document Drafting Service
Generates legal documents based on templates and user information
"""

import json
import re
from datetime import datetime
from typing import Dict, List, Optional, Tuple
from llm import llm
import logging

logger = logging.getLogger(__name__)

class DocumentDrafter:
    """
    Service to draft legal documents based on templates
    """
    
    # Document categories
    DOCUMENT_CATEGORIES = {
        "civil": ["plaint", "written_statement", "agreement_to_sell", "sale_deed", 
                  "partition_deed", "legal_notice_civil", "injunction_application",
                  "probate_petition", "power_of_attorney", "mutation_application"],
        
        "criminal": ["fir_draft", "criminal_complaint", "legal_notice_criminal",
                    "anticipatory_bail", "regular_bail", "quash_petition",
                    "discharge_application", "police_notice_reply"],
        
        "family": ["divorce_petition", "maintenance_application", "child_custody",
                   "settlement_deed_family", "affidavit_consent"],
        
        "commercial": ["breach_of_contract_notice", "service_contract", "nda",
                      "mou", "arbitration_notice", "commercial_plaint"],
        
        "administrative": ["rti_application", "writ_petition", "representation"],
        
        "evidence": ["affidavit", "witness_statement", "list_of_documents"],
        
        "notices": ["demand_notice", "cease_desist", "employment_notice",
                   "consumer_complaint"],
        
        "supporting": ["vakalatnama", "authorization_letter", "undertaking",
                      "indemnity_bond"]
    }
    
    def detect_document_type(self, user_request: str) -> Tuple[str, str]:
        """
        Detect what type of document user wants to draft
        Returns: (category, document_type)
        """
        request_lower = user_request.lower()
        
        # Detection patterns
        patterns = {
            # Civil
            "plaint": r"(plaint|suit|declaration|possession|partition|injunction|specific performance)",
            "legal_notice_civil": r"(legal notice|eviction notice|possession notice|demand notice)",
            "sale_deed": r"(sale deed|conveyance|transfer of property)",
            "partition_deed": r"(partition|family settlement)",
            
            # Criminal
            "fir_draft": r"(fir|first information report|police complaint)",
            "anticipatory_bail": r"(anticipatory bail|section 438|pre-arrest)",
            "criminal_complaint": r"(criminal complaint|private complaint|magistrate complaint)",
            
            # Family
            "divorce_petition": r"(divorce|matrimonial|mutual consent divorce)",
            "maintenance_application": r"(maintenance|alimony|section 125)",
            
            # Commercial
            "breach_of_contract_notice": r"(breach of contract|contract violation)",
            "nda": r"(nda|non.?disclosure|confidentiality)",
            
            # Others
            "rti_application": r"(rti|right to information)",
            "affidavit": r"(affidavit|sworn statement)",
            "demand_notice": r"(demand notice|payment demand|debt recovery)"
        }
        
        for doc_type, pattern in patterns.items():
            if re.search(pattern, request_lower):
                # Find category
                for category, docs in self.DOCUMENT_CATEGORIES.items():
                    if doc_type in docs:
                        logger.info(f"📄 Detected: {doc_type} in category {category}")
                        return category, doc_type
        
        return "general", "unknown"
    
    def extract_information(self, user_description: str, document_type: str) -> Dict:
        """
        Extract required information from user's description using LLM
        """
        extraction_prompt = f"""You are a legal assistant extracting information for drafting a {document_type}.

USER'S DESCRIPTION:
{user_description}

Extract the following information in JSON format. If information is not provided, use "NOT_PROVIDED":

{{
    "parties": {{
        "plaintiff/complainant": {{
            "name": "",
            "address": "",
            "age": "",
            "occupation": ""
        }},
        "defendant/accused": {{
            "name": "",
            "address": "",
            "age": "",
            "occupation": ""
        }}
    }},
    "facts": {{
        "incident_date": "",
        "incident_place": "",
        "brief_facts": "",
        "chronology": []
    }},
    "legal": {{
        "sections_invoked": [],
        "relief_sought": "",
        "value_of_suit": ""
    }},
    "court_details": {{
        "court_name": "",
        "district": "",
        "state": ""
    }},
    "documents": {{
        "available_documents": []
    }}
}}

IMPORTANT: Return ONLY valid JSON, nothing else."""

        try:
            response = llm.invoke(extraction_prompt)
            result = response.content if hasattr(response, 'content') else str(response)
            
            # Extract JSON from response
            json_match = re.search(r'\{.*\}', result, re.DOTALL)
            if json_match:
                extracted_info = json.loads(json_match.group())
                logger.info(f"✓ Extracted information for {document_type}")
                return extracted_info
            else:
                logger.warning("Could not extract JSON, returning empty dict")
                return {}
                
        except Exception as e:
            logger.error(f"Error extracting information: {e}")
            return {}
    
    def generate_document(self, document_type: str, information: Dict) -> str:
        """
        Generate the actual legal document
        """
        generation_prompt = f"""You are an expert Indian legal document drafter. 

DOCUMENT TYPE: {document_type}

INFORMATION PROVIDED:
{json.dumps(information, indent=2)}

Generate a complete, professionally formatted {document_type} following Indian legal standards.

FORMATTING REQUIREMENTS:
1. Use proper legal language and citations
2. Include all standard clauses for this document type
3. Format with proper headings, numbering, and sections
4. Include verification/declaration clauses where applicable
5. Add placeholders [SIGNATURE], [DATE], [SEAL] where needed
6. Use Indian legal terminology (IPC/CrPC/BNS/BNSS as appropriate)

STRUCTURE:
- Header (Court/Authority name if applicable)
- Title of document
- Parties' details
- Facts/Background
- Legal grounds/sections
- Prayer/Relief sought
- Verification
- Footer (Signature blocks)

Generate the complete document now:"""

        try:
            response = llm.invoke(generation_prompt)
            document = response.content if hasattr(response, 'content') else str(response)
            
            logger.info(f"✓ Generated {document_type} ({len(document)} characters)")
            return document
            
        except Exception as e:
            logger.error(f"Error generating document: {e}")
            return f"Error generating document: {str(e)}"
    
    def draft_document(self, user_request: str) -> Dict:
        """
        Complete drafting workflow
        """
        logger.info(f"📝 Drafting request: {user_request[:100]}...")
        
        # Step 1: Detect document type
        category, doc_type = self.detect_document_type(user_request)
        
        if doc_type == "unknown":
            return {
                "success": False,
                "message": "Could not identify document type. Please specify what document you need (e.g., 'Draft a legal notice for eviction')"
            }
        
        # Step 2: Check if enough information provided
        if len(user_request) < 100:
            return {
                "success": False,
                "document_type": doc_type,
                "category": category,
                "message": f"To draft a {doc_type.replace('_', ' ').title()}, please provide:\n"
                          f"- Parties' names and addresses\n"
                          f"- Brief facts and dates\n"
                          f"- Relief/action you want\n"
                          f"- Any relevant documents or agreements",
                "needs_more_info": True
            }
        
        # Step 3: Extract information
        extracted_info = self.extract_information(user_request, doc_type)
        
        # Step 4: Generate document
        document = self.generate_document(doc_type, extracted_info)
        
        # Step 5: Add metadata
        result = {
            "success": True,
            "document_type": doc_type,
            "category": category,
            "document": document,
            "extracted_info": extracted_info,
            "generated_at": datetime.now().isoformat(),
            "disclaimer": "This is a draft document. Please review with a qualified lawyer before filing or execution."
        }
        
        return result

# Initialize service
document_drafter = DocumentDrafter()
