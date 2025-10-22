"""
Voice Service for Speech-to-Text and Text-to-Speech
Supports English, Hindi, and Tamil
"""

import logging
from typing import Optional, Tuple
import io
import speech_recognition as sr
from gtts import gTTS
from pydub import AudioSegment
import tempfile
import os

logger = logging.getLogger(__name__)

class VoiceService:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        # Adjust recognizer settings for better accuracy
        self.recognizer.energy_threshold = 300
        self.recognizer.dynamic_energy_threshold = True
        self.recognizer.pause_threshold = 0.8
        
        # Language mapping for speech recognition (only 3 languages)
        self.speech_languages = {
            'en': 'en-IN',  # English (India)
            'hi': 'hi-IN',  # Hindi
            'ta': 'ta-IN',  # Tamil
        }
        
        # Language mapping for TTS (gTTS format)
        self.tts_languages = {
            'en': 'en',
            'hi': 'hi',
            'ta': 'ta',
        }
        
        logger.info("✓ Voice Service initialized (English, Hindi, Tamil)")
    
    def speech_to_text(self, audio_data: bytes, language: str = 'en') -> Tuple[str, str]:
        """
        Convert speech audio to text with improved format handling
        
        Args:
            audio_data: Audio file bytes (supports wav, mp3, webm, ogg)
            language: Language code (en, hi, ta)
        
        Returns:
            Tuple of (transcribed_text, detected_language)
        """
        temp_file_path = None
        try:
            # Validate input
            if not audio_data or len(audio_data) < 100:
                raise ValueError("Audio data is too small or empty")
            
            # Validate language
            if language not in self.speech_languages:
                logger.warning(f"Unsupported language {language}, defaulting to English")
                language = 'en'
            
            logger.info(f"Processing audio: {len(audio_data)} bytes, language: {language}")
            
            # Create temporary file for audio processing
            with tempfile.NamedTemporaryFile(delete=False, suffix='.webm') as temp_file:
                temp_file.write(audio_data)
                temp_file_path = temp_file.name
            
            try:
                # Try to load audio with pydub
                audio_segment = AudioSegment.from_file(temp_file_path)
                logger.info("Successfully loaded audio file")
            except Exception as format_error:
                logger.warning(f"Failed to load with default format, trying alternatives: {format_error}")
                # Try different format hints
                for fmt in ['webm', 'ogg', 'mp3', 'wav']:
                    try:
                        audio_segment = AudioSegment.from_file(temp_file_path, format=fmt)
                        logger.info(f"Successfully loaded as {fmt}")
                        break
                    except:
                        continue
                else:
                    raise ValueError("Could not decode audio file. Please check your microphone settings.")
            
            # Convert to mono and appropriate sample rate for speech recognition
            audio_segment = audio_segment.set_channels(1)  # Mono
            audio_segment = audio_segment.set_frame_rate(16000)  # 16kHz
            
            # Convert to wav format in memory
            wav_io = io.BytesIO()
            audio_segment.export(wav_io, format='wav')
            wav_io.seek(0)
            
            logger.info(f"Audio converted to WAV: {len(wav_io.getvalue())} bytes")
            
            # Create AudioFile from wav data
            with sr.AudioFile(wav_io) as source:
                # Adjust for ambient noise
                self.recognizer.adjust_for_ambient_noise(source, duration=0.2)
                # Record the audio
                audio = self.recognizer.record(source)
            
            # Get language code for speech recognition
            speech_lang = self.speech_languages[language]
            
            # Perform speech recognition with Google
            logger.info(f"Recognizing speech in language: {speech_lang}")
            text = self.recognizer.recognize_google(audio, language=speech_lang)
            
            if not text or not text.strip():
                raise ValueError("Could not understand the audio. Please try again.")
            
            logger.info(f"✓ Speech recognized ({language}): {text[:100]}")
            return text, language
            
        except sr.UnknownValueError:
            logger.warning("Could not understand audio - UnknownValueError")
            raise ValueError("Could not understand the audio. Please speak clearly and try again.")
        
        except sr.RequestError as e:
            logger.error(f"Speech recognition service error: {e}")
            raise ValueError("Speech recognition service is unavailable. Please check your internet connection.")
        
        except ValueError as ve:
            raise ve
        
        except Exception as e:
            logger.error(f"Error in speech to text: {e}", exc_info=True)
            raise ValueError(f"Failed to process audio: {str(e)}")
        
        finally:
            # Clean up temporary file
            if temp_file_path and os.path.exists(temp_file_path):
                try:
                    os.unlink(temp_file_path)
                    logger.debug("Cleaned up temporary audio file")
                except Exception as e:
                    logger.warning(f"Failed to cleanup temp file: {e}")
    
    def text_to_speech(self, text: str, language: str = 'en') -> bytes:
        """
        Convert text to speech audio
        
        Args:
            text: Text to convert to speech
            language: Language code (en, hi, ta)
        
        Returns:
            Audio file bytes (MP3 format)
        """
        try:
            # Validate input
            if not text or not text.strip():
                raise ValueError("Text cannot be empty")
            
            # Validate language
            if language not in self.tts_languages:
                logger.warning(f"Unsupported TTS language {language}, defaulting to English")
                language = 'en'
            
            # Limit text length for TTS
            max_length = 5000
            if len(text) > max_length:
                logger.warning(f"Text too long ({len(text)} chars), truncating to {max_length}")
                text = text[:max_length] + "..."
            
            # Get language code for TTS
            tts_lang = self.tts_languages[language]
            
            logger.info(f"Generating speech: {len(text)} chars in {tts_lang}")
            
            # Generate speech with gTTS
            tts = gTTS(text=text, lang=tts_lang, slow=False)
            
            # Save to bytes
            audio_io = io.BytesIO()
            tts.write_to_fp(audio_io)
            audio_io.seek(0)
            
            audio_bytes = audio_io.read()
            logger.info(f"✓ Generated speech: {len(audio_bytes)} bytes ({language})")
            
            return audio_bytes
            
        except Exception as e:
            logger.error(f"Error in text to speech: {e}", exc_info=True)
            raise ValueError(f"Failed to generate speech: {str(e)}")
    
    def get_supported_languages(self):
        """Get list of supported languages"""
        return {
            'en': 'English',
            'hi': 'हिन्दी (Hindi)',
            'ta': 'தமிழ் (Tamil)',
        }

# Create singleton instance
voice_service = VoiceService()
