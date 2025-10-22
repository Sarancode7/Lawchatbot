# services/__init__.py
"""
Services package for the Legal Assistant API
"""
from .translator import translator_service
from .pdf_processor import pdf_processor

__all__ = ['translator_service', 'pdf_processor']