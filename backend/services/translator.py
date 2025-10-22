import re
from typing import Optional, Dict, Tuple
from deep_translator import GoogleTranslator
import logging

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class TranslationService:
    """
    Translation service using deep-translator with caching and language detection
    """
    
    def __init__(self):
        self.cache: Dict[str, str] = {}
        self.supported_languages = {
            "en": "English",
            "hi": "Hindi", 
            "ta": "Tamil"
        }
    
    def detect_language(self, text: str) -> str:
        """
        Detect language using Unicode character ranges
        
        Args:
            text: Input text to analyze
            
        Returns:
            Language code (en, hi, ta)
        """
        if not text or not text.strip():
            return "en"
            
        # Count characters in each script
        tamil_chars = len(re.findall(r'[\u0B80-\u0BFF]', text))
        hindi_chars = len(re.findall(r'[\u0900-\u097F]', text))
        english_chars = len(re.findall(r'[a-zA-Z]', text))
        
        # Determine primary language based on character count
        if tamil_chars > 0:
            logger.info(f"Detected Tamil language (Tamil chars: {tamil_chars})")
            return "ta"
        elif hindi_chars > 0:
            logger.info(f"Detected Hindi language (Hindi chars: {hindi_chars})")
            return "hi"
        else:
            logger.info(f"Detected English language (English chars: {english_chars})")
            return "en"
    
    def _create_cache_key(self, text: str, source_lang: str, target_lang: str) -> str:
        """Create a unique cache key for translation"""
        return f"{source_lang}-{target_lang}-{hash(text.strip().lower())}"
    
    def translate(self, text: str, source_lang: str, target_lang: str) -> str:
        """
        Translate text from source language to target language
        
        Args:
            text: Text to translate
            source_lang: Source language code
            target_lang: Target language code
            
        Returns:
            Translated text or original text if translation fails
        """
        if not text or not text.strip():
            return text
            
        # No translation needed if same language
        if source_lang == target_lang:
            return text
        
        # Check cache first
        cache_key = self._create_cache_key(text, source_lang, target_lang)
        if cache_key in self.cache:
            logger.info(f"Using cached translation for: {text[:50]}...")
            return self.cache[cache_key]
        
        try:
            # Perform translation
            translator = GoogleTranslator(source=source_lang, target=target_lang)
            translated_text = translator.translate(text)
            
            # Cache the result
            self.cache[cache_key] = translated_text
            
            logger.info(f"Translated ({source_lang}->{target_lang}): {text[:50]}... -> {translated_text[:50]}...")
            return translated_text
            
        except Exception as e:
            logger.error(f"Translation failed ({source_lang}->{target_lang}): {str(e)}")
            return text  # Return original text on failure
    
    def auto_translate_to_english(self, text: str) -> Tuple[str, str]:
        """
        Detect language and translate to English if needed
        
        Args:
            text: Input text
            
        Returns:
            Tuple of (translated_text, detected_language)
        """
        detected_lang = self.detect_language(text)
        
        if detected_lang == "en":
            return text, detected_lang
        
        translated = self.translate(text, detected_lang, "en")
        return translated, detected_lang
    
    def translate_from_english(self, text: str, target_lang: str) -> str:
        """
        Translate from English to target language
        
        Args:
            text: English text to translate
            target_lang: Target language code
            
        Returns:
            Translated text
        """
        return self.translate(text, "en", target_lang)
    
    def preserve_legal_terms(self, translated_text: str, original_text: str) -> str:
        """
        Preserve legal terms and section numbers in translated text
        
        Args:
            translated_text: Text that was translated
            original_text: Original text containing legal terms
            
        Returns:
            Translated text with legal terms preserved
        """
        # Legal term patterns
        legal_patterns = [
            r'IPC\s*\d+',           # IPC 420
            r'Section\s*\d+',       # Section 420
            r'CrPC\s*\d+',          # CrPC 125
            r'Article\s*\d+',       # Article 370
            r'Act\s*\d+',           # Act 2005
            r'Rule\s*\d+',          # Rule 15
            r'\d+A?',               # Just numbers like 420, 498A
        ]
        
        preserved_text = translated_text
        
        # Find and preserve legal terms from original
        for pattern in legal_patterns:
            original_matches = re.findall(pattern, original_text, re.IGNORECASE)
            for match in original_matches:
                # Replace similar patterns in translated text with original term
                preserved_text = re.sub(pattern, match, preserved_text, count=1, flags=re.IGNORECASE)
        
        return preserved_text
    
    def get_cache_stats(self) -> Dict:
        """Get translation cache statistics"""
        return {
            "cached_translations": len(self.cache),
            "supported_languages": self.supported_languages,
            "cache_keys": list(self.cache.keys())[:10]  # Show first 10 for debugging
        }
    
    def clear_cache(self) -> None:
        """Clear translation cache"""
        cache_count = len(self.cache)
        self.cache.clear()
        logger.info(f"Cleared {cache_count} cached translations")
    
    def is_supported_language(self, lang_code: str) -> bool:
        """Check if language is supported"""
        return lang_code in self.supported_languages

# Create a singleton instance
translator_service = TranslationService()