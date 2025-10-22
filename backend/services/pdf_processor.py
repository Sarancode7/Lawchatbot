import pdfplumber
import re
from typing import Dict, Optional, Tuple
import logging
from io import BytesIO
import pytesseract
from pdf2image import convert_from_bytes
from PIL import Image, ImageEnhance, ImageFilter
import numpy as np
import cv2

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class PDFProcessor:
    """
    Advanced PDF processing service for FIR documents with enhanced OCR
    Supports bilingual FIRs (English, Hindi, Marathi, Tamil)
    """
    
    def __init__(self):
        self.fir_keywords = [
            'fir', 'first information report', 'police station',
            'complaint', 'complainant', 'accused', 'section', 'ipc', 'bns', 'bnss',
            'cr. no', 'case no', 'offense', 'offence', 'investigation',
            'थाना', 'प्रथम सूचना रिपोर्ट', 'शिकायत', 'आरोपी', 'धारा',
            'प्रथम खबर', 'ठाणे', 'गुन्हा', 'अहवाल',  # Marathi
            'காவல் நிலையம்', 'முதல் தகவல் அறிக்கை', 'புகார்', 'குற்றம்'  # Tamil
        ]
        self.max_pages = 8
        # Uncomment and update path if on Windows
        # pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
    
    def preprocess_image(self, image, progress_callback=None):
        """Advanced image preprocessing for better OCR accuracy"""
        if progress_callback:
            progress_callback("Preprocessing image...")
        
        try:
            img_array = np.array(image)
            
            # Convert to grayscale
            if len(img_array.shape) == 3:
                gray = cv2.cvtColor(img_array, cv2.COLOR_RGB2GRAY)
            else:
                gray = img_array
            
            # Denoise
            denoised = cv2.fastNlMeansDenoising(gray, None, 10, 7, 21)
            
            # CLAHE for contrast enhancement
            clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8,8))
            contrast = clahe.apply(denoised)
            
            # Binarization
            _, binary = cv2.threshold(contrast, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            
            processed_image = Image.fromarray(binary)
            return processed_image
            
        except Exception as e:
            logger.warning(f"Preprocessing failed, using original: {e}")
            return image
    
    def detect_dominant_language(self, sample_text):
        """Detect dominant language for optimal Tesseract config"""
        hindi_chars = len(re.findall(r'[\u0900-\u097F]', sample_text))
        tamil_chars = len(re.findall(r'[\u0B80-\u0BFF]', sample_text))
        english_chars = len(re.findall(r'[a-zA-Z]', sample_text))
        
        total_chars = hindi_chars + tamil_chars + english_chars
        
        if total_chars == 0:
            return 'eng+hin+tam'
        
        if english_chars / total_chars > 0.7:
            if hindi_chars > tamil_chars:
                return 'eng+hin'
            elif tamil_chars > 0:
                return 'eng+tam'
            else:
                return 'eng'
        elif hindi_chars / total_chars > 0.1:
            return 'eng+hin+mar'  # Added Marathi
        elif tamil_chars / total_chars > 0.1:
            return 'eng+tam'
        
        return 'eng+hin+tam'
    
    def get_ocr_confidence(self, image, lang='eng'):
        """Get OCR confidence score"""
        try:
            data = pytesseract.image_to_data(image, lang=lang, output_type=pytesseract.Output.DICT)
            confidences = [int(conf) for conf in data['conf'] if conf != '-1']
            if confidences:
                return sum(confidences) / len(confidences)
            return 0
        except:
            return 0
    
    def extract_text_from_pdf(self, pdf_file: bytes, progress_callback=None) -> Tuple[str, bool, Dict]:
        """Extract text with advanced OCR"""
        quality_metrics = {
            'total_pages': 0,
            'ocr_used': False,
            'average_confidence': 0,
            'low_quality_pages': [],
            'language_detected': 'eng'
        }
        
        try:
            if progress_callback:
                progress_callback("Attempting text extraction...")
            
            text = self._extract_text_normal(pdf_file)
            
            if len(text.strip()) > 100:
                logger.info(f"Extracted {len(text)} characters using normal extraction")
                if progress_callback:
                    progress_callback("Text extraction completed")
                quality_metrics['ocr_used'] = False
                return text.strip(), False, quality_metrics
            
            logger.info("Using advanced OCR...")
            if progress_callback:
                progress_callback("Image-based PDF detected. Starting OCR...")
            
            text, quality_metrics = self._extract_text_with_advanced_ocr(pdf_file, progress_callback)
            
            if progress_callback:
                progress_callback("OCR completed")
            
            return text.strip(), True, quality_metrics
            
        except Exception as e:
            logger.error(f"Error extracting PDF: {str(e)}")
            raise Exception(f"Failed to extract text: {str(e)}")
    
    def _extract_text_normal(self, pdf_file: bytes) -> str:
        """Extract from text-based PDF"""
        text = ""
        with pdfplumber.open(BytesIO(pdf_file)) as pdf:
            pages_to_process = min(len(pdf.pages), self.max_pages)
            for i, page in enumerate(pdf.pages[:pages_to_process]):
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
        return text
    
    def _extract_text_with_advanced_ocr(self, pdf_file: bytes, progress_callback=None) -> Tuple[str, Dict]:
        """Advanced OCR with preprocessing"""
        quality_metrics = {
            'total_pages': 0,
            'ocr_used': True,
            'average_confidence': 0,
            'low_quality_pages': [],
            'language_detected': 'eng'
        }
        
        try:
            if progress_callback:
                progress_callback("Converting PDF to high-quality images...")
            
            images = convert_from_bytes(
                pdf_file,
                first_page=1,
                last_page=self.max_pages,
                dpi=500
            )
            
            quality_metrics['total_pages'] = len(images)
            logger.info(f"Processing {len(images)} pages with OCR...")
            
            # Language detection
            if progress_callback:
                progress_callback("Detecting language...")
            
            sample_img = self.preprocess_image(images[0])
            sample_text = pytesseract.image_to_string(sample_img, lang='eng+hin+tam')
            detected_lang = self.detect_dominant_language(sample_text)
            quality_metrics['language_detected'] = detected_lang
            logger.info(f"Detected language: {detected_lang}")
            
            custom_config = f'--oem 3 --psm 3 -l {detected_lang}'
            
            all_text = []
            confidences = []
            
            for i, image in enumerate(images):
                if progress_callback:
                    percentage = int((i + 1) / len(images) * 100)
                    progress_callback(f"Processing page {i+1}/{len(images)} ({percentage}%)...")
                
                try:
                    processed_img = self.preprocess_image(image)
                    page_text = pytesseract.image_to_string(processed_img, config=custom_config)
                    
                    confidence = self.get_ocr_confidence(processed_img, detected_lang)
                    confidences.append(confidence)
                    
                    if confidence < 60:
                        quality_metrics['low_quality_pages'].append(i + 1)
                    
                    if page_text.strip():
                        all_text.append(f"\n=== Page {i+1} ===\n{page_text}")
                        logger.info(f"Page {i+1}: {len(page_text)} chars (Confidence: {confidence:.1f}%)")
                    
                except Exception as page_error:
                    logger.error(f"Error on page {i+1}: {str(page_error)}")
                    quality_metrics['low_quality_pages'].append(i + 1)
                    continue
            
            if not all_text:
                raise Exception("No text extracted from any page")
            
            if confidences:
                quality_metrics['average_confidence'] = sum(confidences) / len(confidences)
            
            final_text = "\n\n".join(all_text)
            logger.info(f"OCR: {len(final_text)} characters, Confidence: {quality_metrics['average_confidence']:.1f}%")
            
            return final_text, quality_metrics
            
        except Exception as e:
            logger.error(f"OCR failed: {str(e)}")
            raise Exception(f"OCR failed: {str(e)}")
    
    def is_fir_document(self, text: str) -> bool:
        """Detect if document is FIR"""
        text_lower = text.lower()
        keyword_matches = sum(1 for kw in self.fir_keywords if kw in text_lower)
        
        found_keywords = [kw for kw in self.fir_keywords if kw in text_lower]
        logger.info(f"FIR keywords found: {found_keywords}")
        logger.info(f"Total matches: {keyword_matches}")
        
        is_fir = keyword_matches >= 2  # At least 2 keywords
        logger.info(f"FIR detection: {'YES' if is_fir else 'NO'}")
        return is_fir
    
    def extract_fir_details(self, text: str) -> Dict:
        """Extract ALL key FIR details with improved patterns"""
        details = {
            "fir_number": self._extract_fir_number(text),
            "police_station": self._extract_police_station(text),
            "district": self._extract_district(text),
            "sections": self._extract_sections(text),
            "date": self._extract_date(text),
            "time": self._extract_time(text),
            "complainant": self._extract_complainant(text),
            "accused": self._extract_accused(text),
            "incident_description": self._extract_incident(text),
            "acts": self._extract_acts(text)
        }
        
        logger.info(f"Extracted FIR details: {details}")
        return {k: v for k, v in details.items() if v}
    
    def _extract_fir_number(self, text: str) -> Optional[str]:
        """Extract FIR number - improved patterns"""
        patterns = [
            r'FIR\s*No\.?\s*[:\(]?\s*([O0]?\d+)',
            r'F\.?I\.?R\.?\s*No\.?\s*[:\(]?\s*([O0]?\d+)',
            r'प्रथम\s*खबर\s*क्र\.?\s*[:\(]?\s*([O0]?\d+)',  # Marathi
            r'CR\.?\s*No\.?\s*[:\(]?\s*(\d+)',
            r'Case\s*No\.?\s*[:\(]?\s*(\d+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).replace('O', '0')
        return None
    
    def _extract_police_station(self, text: str) -> Optional[str]:
        """Extract police station"""
        patterns = [
            r'P\.?S\.?\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:\n|District|Year|FIR)',
            r'Police\s+Station\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:\n|District)',
            r'ठाणे\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:\n|जिल्हा)',  # Marathi
            r'P\.S\.\s*\(ठाणे\)\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                station = re.sub(r'\s+', ' ', match.group(1).strip())
                return station[:100]
        return None
    
    def _extract_district(self, text: str) -> Optional[str]:
        """Extract district"""
        patterns = [
            r'District\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:\n|P\.S\.|Police)',
            r'जिल्हा\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+)',  # Marathi
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()[:50]
        return None
    
    def _extract_sections(self, text: str) -> Optional[str]:
        """Extract legal sections - ENHANCED FOR CORRUPTION ACT"""
        sections_found = {}
        
        patterns = [
            # Corruption Act patterns - PRIORITY
            r'(?:भ्रष्टाचार\s+प्रतिबंधक\s+अधिनियम|Prevention\s+of\s+Corruption\s+Act),?\s*१?९?८?८?\s*(\d+)',
            r'Section\s+(\d+)\s+of\s+(?:the\s+)?Prevention\s+of\s+Corruption\s+Act',
            
            # BNS/BNSS patterns
            r'Section\s+(\d+[A-Z]?)\s+B\.?N\.?S\.?S?',
            r'कलम\s+(\d+[A-Z]?)\s+.*?बी\.?\s*एन\.?\s*एस',
            
            # IPC patterns
            r'Section\s+(\d+[A-Z]?)\s+I\.?P\.?C',
            r'धारा\s+(\d+[A-Z]?)',
        ]
        
        for pattern in patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                section_num = match.group(1)
                full_match = match.group(0)
                
                if 'Corruption' in full_match or 'भ्रष्टाचार' in full_match:
                    sections_found[section_num] = 'Prevention of Corruption Act, 1988'
                elif 'B.N.S' in full_match.upper():
                    sections_found[section_num] = 'BNS'
                elif section_num not in sections_found:
                    sections_found[section_num] = 'IPC'
        
        if sections_found:
            return ", ".join([f"Section {s} of {act}" for s, act in sections_found.items()][:5])
        return None
    
    def _extract_acts(self, text: str) -> Optional[str]:
        """Extract Acts/Laws mentioned"""
        acts = []
        
        act_patterns = [
            r'(Prevention\s+of\s+Corruption\s+Act,?\s*\d{4})',
            r'(भ्रष्टाचार\s+प्रतिबंधक\s+अधिनियम,?\s*\d{4})',
            r'(Indian\s+Penal\s+Code)',
            r'(Bharatiya\s+Nyaya\s+Sanhita)',
        ]
        
        for pattern in act_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            acts.extend(matches)
        
        return ", ".join(set(acts)) if acts else None
    
    def _extract_date(self, text: str) -> Optional[str]:
        """Extract date - improved"""
        patterns = [
            r'Date.*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',
            r'दिनांक.*?(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})',  # Hindi/Marathi
            r'(\d{1,2}[/-]\d{1,2}[/-]\d{4})',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None
    
    def _extract_time(self, text: str) -> Optional[str]:
        """Extract time of incident"""
        patterns = [
            r'Time.*?(\d{1,2}:\d{2})',
            r'वेळ.*?(\d{1,2}:\d{2})',  # Marathi
            r'(\d{1,2}:\d{2}\s*(?:बजे|hrs|hours)?)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None
    
    def _extract_complainant(self, text: str) -> Optional[str]:
        """Extract complainant name with full details"""
        patterns = [
            # Pattern 1: Full format with Age/Occupation
            r'(?:Complainant|तक्रारदार|फिर्यादी|Informant)\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:,?\s*(?:Age|वय|उमर)\s*[:\(]?\s*\d+)',
            # Pattern 2: Name before Age/Birth Year
            r'([A-Za-zऀ-ॿ\s]{10,50}?)(?:,?\s*(?:Age|वय|Birth\s*Year|जन्म)\s*[:\(]?\s*\d+)',
            # Pattern 3: After section number like "9." or "10."
            r'(?:9\.|10\.)\s*([A-Za-zऀ-ॿ\s]+?)(?:,|\n|वय)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                name = re.sub(r'\s+', ' ', match.strip())
                # Filter out generic words
                if len(name) > 10 and 'FIR' not in name and 'Station' not in name:
                    return name[:150]
        return None
    def _extract_accused(self, text: str) -> Optional[str]:
        """Extract accused name with full details"""
        patterns = [
            # Pattern 1: After "Accused" keyword
            r'(?:Accused|आरोपी|आरोप)\s*[:\(]?\s*([A-Za-zऀ-ॿ\s]+?)(?:,?\s*(?:Age|वय)\s*[:\(]?\s*\d+)',
            # Pattern 2: Name before Age in accused context
            r'(?:आरोपी.*?\n\s*|\bनाव\b.*?\n\s*)([A-Za-zऀ-ॿ\s]{10,50}?)(?:,?\s*(?:Age|वय)\s*[:\(]?\s*\d+)',
            # Pattern 3: Near section numbers
            r'(?:11\.|12\.)\s*([A-Za-zऀ-ॿ\s]+?)(?:,|\n|वय)',
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                name = re.sub(r'\s+', ' ', match.strip())
                if len(name) > 10 and 'Complainant' not in name:
                    return name[:150]
        return None

    
    def _extract_incident(self, text: str) -> Optional[str]:
        """Extract incident description"""
        patterns = [
            r'Brief\s+Facts\s*[:\(]?\s*([^\n]{50,500})',
            r'Incident\s*[:\(]?\s*([^\n]{50,500})',
            r'घटना\s*[:\(]?\s*([^\n]{50,500})',  # Hindi
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1).strip()[:500]
        
        # Fallback: get first substantial text block
        lines = [line.strip() for line in text.split('\n') if len(line.strip()) > 50]
        if lines:
            return lines[0][:500]
        
        return None
    
    def validate_fir_extraction(self, text: str, fir_details: Dict) -> Dict:
        """Validate extraction quality"""
        validation = {
            'is_valid': True,
            'missing_fields': [],
            'needs_manual_input': False
        }
        
        critical_fields = ['fir_number', 'sections', 'date']
        for field in critical_fields:
            if not fir_details.get(field):
                validation['missing_fields'].append(field)
        
        if len(validation['missing_fields']) >= 2:
            validation['is_valid'] = False
            validation['needs_manual_input'] = True
        
        return validation

# Create singleton
pdf_processor = PDFProcessor()
