"""
NLP processing layer for content analysis
"""
from typing import Dict, Optional, List, Tuple, Any
import re
from dataclasses import dataclass, field
import asyncio
import logging
import threading

# These would be imported when packages are installed:
# from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
# from transformers import pipeline
import syllables
import cmudict
# from sentence_transformers import SentenceTransformer

logger = logging.getLogger(__name__)

# Global singleton instance and lock for preventing multiple model loads
_nlp_instance = None
_nlp_lock = threading.Lock()

def get_nlp_processor(config):
    """Get singleton NLP processor instance to prevent multiple model loads"""
    global _nlp_instance
    
    if _nlp_instance is None:
        with _nlp_lock:
            if _nlp_instance is None:
                logger.info("Creating singleton NLP processor instance")
                _nlp_instance = NLPProcessor(config)
    
    return _nlp_instance

def reset_nlp_processor():
    """Reset the singleton (mainly for testing)"""
    global _nlp_instance
    with _nlp_lock:
        _nlp_instance = None

@dataclass
class NLPResult:
    """Container for NLP analysis results"""
    sentiment: Optional[Dict] = None
    is_haiku: bool = False
    haiku_lines: Optional[List[str]] = None
    semantic_similarity: Optional[float] = None
    entities: Optional[List[str]] = None
    language: Optional[str] = None
    category_similarities: Optional[Dict[str, float]] = None  # category_name -> best_similarity_score

class NLPProcessor:
    """
    Unified NLP processor for multiple analysis types
    """
    
    def __init__(self, config):
        self.config = config
        self.models_loaded = False
        self.semantic_cache = {}
        self._init_lock = threading.Lock()  # Use threading lock instead of asyncio lock
        
        # Initialize model instances to None
        self.vader = None
        self.sentiment_pipeline = None
        self.semantic_model = None
        
        # CMUdict cache for syllable counting
        self._cmudict_cache = None
        
        # Don't initialize models here - do it lazily when needed
    
    def _init_models(self):
        """Initialize NLP models based on configuration"""
        try:
            # Get NLP config
            nlp_config = self.config.nlp
            
            # Determine device to use - force CPU to avoid meta tensor issues
            device = "cpu"  # Force CPU usage to avoid device switching issues
            
            # Add delay to avoid rate limiting when multiple instances try to load simultaneously
            import time
            import random
            delay = random.uniform(0.5, 2.0)  # Random delay between 0.5-2 seconds
            logger.info(f"Waiting {delay:.1f}s before loading models to avoid rate limiting")
            time.sleep(delay)
            
            # Sentiment Analysis Models
            if nlp_config.enable_sentiment:
                try:
                    from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
                    self.vader = SentimentIntensityAnalyzer()
                    logger.info("VADER sentiment analyzer loaded")
                except ImportError:
                    logger.warning("VADER not available")
                    self.vader = None
                
                # Transformer model for more sophisticated analysis (optional)
                if nlp_config.enable_transformer_sentiment:
                    try:
                        from transformers import pipeline
                        import torch
                        import os
                        
                        # Set environment variables to reduce concurrent downloads and disable progress bars
                        os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
                        os.environ['TOKENIZERS_PARALLELISM'] = 'false'
                        os.environ['TRANSFORMERS_VERBOSITY'] = 'error'
                        os.environ['HF_HUB_VERBOSITY'] = 'error'
                        
                        # Set torch to use CPU and avoid meta device issues
                        torch.set_default_device('cpu')
                        
                        logger.info("Loading transformer sentiment model...")
                        self.sentiment_pipeline = pipeline(
                            "sentiment-analysis",
                            model=nlp_config.sentiment_model,
                            device=-1,  # CPU only
                            torch_dtype=torch.float32,  # Explicit dtype to avoid meta tensor issues
                            model_kwargs={
                                "torch_dtype": torch.float32,
                                "device_map": None,  # Disable device mapping
                                "low_cpu_mem_usage": True,  # Reduce memory usage
                            }
                        )
                        logger.info("Transformer sentiment model loaded successfully")
                    except ImportError:
                        logger.warning("Transformers not available")
                        self.sentiment_pipeline = None
                    except Exception as e:
                        logger.error(f"Error loading transformer model: {e}")
                        self.sentiment_pipeline = None
                else:
                    logger.info("Transformer sentiment analysis disabled by configuration")
                    self.sentiment_pipeline = None
            
            # Add another delay before loading the next model
            time.sleep(1.0)
            
            # Semantic Similarity Model
            if nlp_config.enable_semantic_matching and nlp_config.enable_sentence_transformers:
                try:
                    from sentence_transformers import SentenceTransformer
                    import torch
                    import os
                    
                    # Set environment variables to reduce concurrent downloads and disable progress bars
                    os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
                    os.environ['TRANSFORMERS_VERBOSITY'] = 'error'
                    os.environ['HF_HUB_VERBOSITY'] = 'error'
                    
                    logger.info("Loading semantic similarity model...")
                    # Force CPU for sentence transformers to avoid MPS/meta device issues
                    self.semantic_model = SentenceTransformer(
                        nlp_config.semantic_model,
                        device='cpu',  # Force CPU usage
                        cache_folder=None,  # Use default cache
                    )
                    logger.info("Semantic similarity model loaded successfully")
                except ImportError:
                    logger.warning("Sentence transformers not available")
                    self.semantic_model = None
                except Exception as e:
                    logger.error(f"Error loading semantic model: {e}")
                    self.semantic_model = None
            else:
                if not nlp_config.enable_semantic_matching:
                    logger.info("Semantic matching disabled by configuration")
                else:
                    logger.info("Sentence transformers disabled by configuration")
                self.semantic_model = None
            
            self.models_loaded = True
            logger.info("NLP models initialization completed successfully")
            
        except Exception as e:
            logger.error(f"Error initializing NLP models: {e}")
            # Fall back to VADER only if available
            try:
                from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer
                self.vader = SentimentIntensityAnalyzer()
                logger.info("VADER sentiment analyzer loaded as fallback")
                self.models_loaded = True
            except ImportError:
                logger.error("No NLP models available")
                self.models_loaded = False
    
    def _ensure_models_loaded(self):
        """Ensure models are loaded, with thread safety"""
        if self.models_loaded:
            return
        
        with self._init_lock:
            if not self.models_loaded:
                self._init_models()
    
    async def analyze(self, text: str) -> NLPResult:
        """
        Perform all configured NLP analyses on text
        """
        result = NLPResult()
        
        # Initialize models if not already done
        if not self.models_loaded:
            self._ensure_models_loaded()
        
        # Clean text
        text = self._clean_text(text)
        
        if not text:
            return result
        
        # Language Detection (do this first to filter out non-English)
        language = self._detect_language(text)
        result.language = language
        
        # Skip further processing if not English
        if language != 'en':
            return result
        
        # Sentiment Analysis
        if self.config.nlp.enable_sentiment:
            result.sentiment = await self._analyze_sentiment(text)
        
        # Haiku Detection
        if self.config.nlp.enable_haiku_detection:
            is_haiku, lines = self._detect_haiku(text)
            result.is_haiku = is_haiku
            result.haiku_lines = lines
        
        return result
    
    def _clean_text(self, text: str) -> str:
        """Clean and normalize text"""
        if not text:
            return ""
        
        # Remove URLs
        text = re.sub(r'https?://\S+', '', text)
        # Remove mentions but keep the context
        text = re.sub(r'@\w+', '', text)
        # Remove extra whitespace
        text = ' '.join(text.split())
        # Truncate to max length
        if len(text) > self.config.nlp.max_text_length:
            text = text[:self.config.nlp.max_text_length]
        
        return text.strip()
    
    async def _analyze_sentiment(self, text: str) -> Dict:
        """
        Analyze sentiment using multiple methods
        """
        sentiment = {}
        
        # VADER Analysis (optimized for social media)
        if hasattr(self, 'vader') and self.vader:
            try:
                vader_scores = self.vader.polarity_scores(text)
                sentiment['vader'] = {
                    'compound': vader_scores['compound'],
                    'positive': vader_scores['pos'],
                    'negative': vader_scores['neg'],
                    'neutral': vader_scores['neu']
                }
            except Exception as e:
                logger.debug(f"VADER analysis failed: {e}")
        
        # Transformer Analysis (if available)
        if hasattr(self, 'sentiment_pipeline') and self.sentiment_pipeline:
            try:
                result = self.sentiment_pipeline(text[:512])[0]  # Truncate for model
                sentiment['transformer'] = {
                    'label': result['label'],
                    'score': result['score']
                }
            except Exception as e:
                logger.debug(f"Transformer analysis failed: {e}")
        
        # Combined score
        if 'vader' in sentiment and 'transformer' in sentiment:
            # Weight transformer more heavily
            compound = sentiment['vader']['compound'] * 0.3
            transformer_label = sentiment['transformer']['label'].lower()
            transformer_score = sentiment['transformer']['score']
            
            if transformer_label in ['positive', 'label_2']:
                # Truly positive
                compound += transformer_score * 0.7
            elif transformer_label in ['negative', 'label_0']:
                # Truly negative
                compound -= transformer_score * 0.7
            else:
                # Neutral (label_1) - don't add or subtract much, just slight adjustment toward neutral
                # For neutral, we reduce the impact and push toward neutral (0)
                compound = compound * 0.5  # Reduce VADER influence for neutral content
            
            sentiment['combined_score'] = max(-1, min(1, compound))
        elif 'vader' in sentiment:
            sentiment['combined_score'] = sentiment['vader']['compound']
        else:
            sentiment['combined_score'] = 0.0
        
        return sentiment
    
    def _detect_haiku(self, text: str) -> Tuple[bool, Optional[List[str]]]:
        """
        Detect if text forms a haiku (5-7-5 syllable pattern) using word-by-word processing.
        Ignores line breaks and filters out posts with hashtags, links, or technical content.
        """
        # Early filtering: reject posts with hashtags or links
        if '#' in text or 'http' in text.lower() or 'www.' in text.lower():
            return False, None
        
        # Filter out technical/coded content by checking for:
        # 1. Too many all-caps words (acronyms)
        # 2. Too many numbers
        # 3. Excessive punctuation (other than . and ,)
        
        words = [word.strip() for word in text.split() if word.strip()]
        if len(words) < 6 or len(words) > 20:
            return False, None
        
        # Count all-caps words (likely acronyms/technical terms)
        all_caps_count = sum(1 for word in words if word.isupper() and len(word) > 1)
        caps_ratio = all_caps_count / len(words) if words else 0
        
        # Count words containing numbers
        number_words = sum(1 for word in words if any(c.isdigit() for c in word))
        number_ratio = number_words / len(words) if words else 0
        
        # Count excessive punctuation (excluding . and ,)
        import re
        bad_punct_count = len(re.findall(r'[^\w\s.,]', text))
        bad_punct_ratio = bad_punct_count / len(text) if text else 0
        
        # Reject if too technical/coded:
        # - More than 30% all-caps words
        # - More than 20% words with numbers  
        # - More than 5% bad punctuation
        if caps_ratio > 0.3 or number_ratio > 0.2 or bad_punct_ratio > 0.05:
            return False, None
        
        # Try to build haiku word by word
        haiku_parts = self._build_haiku_from_words(words)
        
        if haiku_parts:
            return True, haiku_parts
        
        return False, None
    
    def _build_haiku_from_words(self, words: List[str]) -> Optional[List[str]]:
        """
        Build haiku by adding words one at a time to achieve 5-7-5 pattern.
        Returns the three lines if successful, None otherwise.
        """
        word_idx = 0
        haiku_lines = []
        target_syllables = [5, 7, 5]
        
        for line_num in range(3):
            current_line_words = []
            current_syllables = 0
            target = target_syllables[line_num]
            
            # Add words one by one until we hit the target syllable count
            while word_idx < len(words) and current_syllables < target:
                word = words[word_idx]
                word_syllables = self._count_syllables_accurate(word)
                
                # If adding this word would exceed the target, it's not a haiku
                if current_syllables + word_syllables > target:
                    return None
                
                current_line_words.append(word)
                current_syllables += word_syllables
                word_idx += 1
            
            # If we didn't hit the exact target, it's not a haiku
            if current_syllables != target:
                return None
            
            haiku_lines.append(' '.join(current_line_words))
        
        # If we haven't used all words, it's not a haiku
        if word_idx != len(words):
            return None
        
        return haiku_lines
    
    def _count_syllables_accurate(self, word: str) -> int:
        """
        Count syllables in a word using CMUdict for maximum accuracy.
        Falls back to heuristic method if word is not in CMUdict.
        Includes manual overrides for common haiku words.
        """
        # Clean the word of punctuation
        clean_word = re.sub(r'[^a-zA-Z]', '', word)
        
        if not clean_word:
            return 0
        
        # Manual overrides for common haiku words that libraries often get wrong
        syllable_overrides = {
            'silence': 2,  # si-lence (traditional haiku counting)
            'fire': 1,     # often counted as 2 but traditionally 1 in haiku
            'hour': 1,     # often counted as 2 but traditionally 1
            'our': 1,      # often counted as 2 but traditionally 1
            'flower': 2,   # flow-er (traditional haiku counting)
            'power': 2,    # pow-er (traditional haiku counting)
        }
        
        clean_lower = clean_word.lower()
        if clean_lower in syllable_overrides:
            return syllable_overrides[clean_lower]
        
        try:
            # Load CMUdict once and cache it
            if self._cmudict_cache is None:
                import cmudict
                self._cmudict_cache = cmudict.dict()
            
            if clean_lower in self._cmudict_cache:
                # CMUdict entries are lists of phoneme lists
                # Count the number of vowel phonemes (which end in digits 0-2)
                phonemes = self._cmudict_cache[clean_lower][0]  # Take first pronunciation
                syllable_count = sum(1 for phoneme in phonemes if phoneme[-1].isdigit())
                return max(1, syllable_count)
            else:
                # Word not in CMUdict, fall back to syllables library
                import syllables
                count = syllables.estimate(clean_word)
                return max(1, count)
        except (ImportError, Exception) as e:
            logger.debug(f"Error in CMUdict syllable counting for '{word}': {e}")
            # Fallback to the existing heuristic method
            return self._count_syllables(clean_word)

    def _compute_text_similarity(self, text1: str, text2: str) -> float:
        """
        Compute semantic similarity between two texts
        """
        try:
            if not hasattr(self, 'semantic_model') or not self.semantic_model:
                return 0.0
            
            # Temporarily disable progress bars during encoding
            import os
            old_disable = os.environ.get('HF_HUB_DISABLE_PROGRESS_BARS', '0')
            os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
            
            try:
                # Get embeddings
                embedding1 = self.semantic_model.encode(text1, show_progress_bar=False)
                embedding2 = self.semantic_model.encode(text2, show_progress_bar=False)
            finally:
                # Restore original setting
                os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = old_disable
            
            # Compute cosine similarity
            import numpy as np
            similarity = np.dot(embedding1, embedding2) / (
                np.linalg.norm(embedding1) * np.linalg.norm(embedding2)
            )
            
            return float(similarity)
        except Exception as e:
            logger.debug(f"Text similarity computation failed: {e}")
            return 0.0
    
    async def compute_semantic_similarity(self, text1: str, text2: str) -> float:
        """
        Compute semantic similarity between two texts
        """
        if not self.config.nlp.enable_semantic_matching or not hasattr(self, 'semantic_model'):
            logger.debug("Semantic matching disabled or semantic model not available")
            return 0.0
        
        if not self.semantic_model:
            logger.debug("Semantic model is None")
            return 0.0
        
        try:
            # Get embeddings
            embedding1 = self._get_embedding(text1)
            embedding2 = self._get_embedding(text2)
            
            if embedding1 is None or embedding2 is None:
                logger.debug("One or both embeddings are None")
                return 0.0
            
            # Compute cosine similarity
            import numpy as np
            similarity = np.dot(embedding1, embedding2) / (
                np.linalg.norm(embedding1) * np.linalg.norm(embedding2)
            )
            
            result = float(similarity)
            logger.debug(f"Computed semantic similarity: {result:.3f}")
            return result
        except Exception as e:
            logger.warning(f"Semantic similarity computation failed: {e}")
            return 0.0

    async def compute_batch_semantic_similarities(self, text: str, categories: Dict[str, List[str]]) -> Dict[str, float]:
        """
        Compute semantic similarities for multiple categories in batch
        
        Args:
            text: The input text to compare
            categories: Dict of category_name -> list of topics
        
        Returns:
            Dict of category_name -> best_similarity_score for that category
        """
        # Initialize models if not already done
        if not self.models_loaded:
            self._ensure_models_loaded()
        
        if not self.config.nlp.enable_semantic_matching or not hasattr(self, 'semantic_model'):
            logger.debug("Semantic matching disabled or semantic model not available")
            return {}
        
        if not self.semantic_model:
            logger.debug("Semantic model is None")
            return {}
        
        try:
            # Get embedding for the input text once
            text_embedding = self._get_embedding(text)
            if text_embedding is None:
                logger.debug("Text embedding is None")
                return {}
            
            category_scores = {}
            
            for category_name, topics in categories.items():
                best_score = 0.0
                best_topic = None
                
                for topic in topics:
                    try:
                        # Get topic embedding
                        topic_embedding = self._get_embedding(topic)
                        if topic_embedding is None:
                            continue
                        
                        # Compute cosine similarity
                        import numpy as np
                        similarity = np.dot(text_embedding, topic_embedding) / (
                            np.linalg.norm(text_embedding) * np.linalg.norm(topic_embedding)
                        )
                        
                        similarity_score = float(similarity)
                        logger.debug(f"Batch similarity '{text[:30]}...' <-> '{topic}': {similarity_score:.3f}")
                        
                        if similarity_score > best_score:
                            best_score = similarity_score
                            best_topic = topic
                            
                    except Exception as e:
                        logger.warning(f"Batch similarity computation failed for topic '{topic}': {e}")
                
                if best_score > 0:
                    category_scores[category_name] = best_score
                    logger.debug(f"Category '{category_name}' best score: {best_score:.3f} (topic: '{best_topic}')")
            
            return category_scores
            
        except Exception as e:
            logger.warning(f"Batch semantic similarity computation failed: {e}")
            return {}
    
    def _get_embedding(self, text: str):
        """
        Get semantic embedding for text (with caching)
        """
        if not text or not text.strip():
            return None
            
        if text in self.semantic_cache:
            return self.semantic_cache[text]
        
        if not self.semantic_model:
            logger.debug("Semantic model is not available")
            return None
        
        # Temporarily disable progress bars during encoding
        import os
        old_disable = os.environ.get('HF_HUB_DISABLE_PROGRESS_BARS', '0')
        os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = '1'
        
        try:
            embedding = self.semantic_model.encode(text, show_progress_bar=False)
            if embedding is None:
                logger.debug("Semantic model returned None embedding")
                return None
        except Exception as e:
            logger.debug(f"Error getting embedding: {e}")
            return None
        finally:
            # Restore original setting
            os.environ['HF_HUB_DISABLE_PROGRESS_BARS'] = old_disable
        
        # Cache management (simple LRU)
        if len(self.semantic_cache) > 1000:
            # Remove oldest entries
            for key in list(self.semantic_cache.keys())[:100]:
                del self.semantic_cache[key]
        
        self.semantic_cache[text] = embedding
        return embedding
    
    def _detect_language(self, text: str) -> str:
        """
        Detect the language of the text
        Returns ISO language code (e.g., 'en', 'es', 'fr')
        """
        try:
            from langdetect import detect, LangDetectException
            
            # Need at least some text for reliable detection
            if len(text.strip()) < 10:
                return 'unknown'
            
            detected = detect(text)
            return detected
            
        except (ImportError, LangDetectException):
            # If detection fails, assume English for backward compatibility
            return 'en'
        except Exception:
            # Any other error, assume English
            return 'en'

# Global lock for singleton pattern
_nlp_instance = None
_nlp_lock = threading.Lock()

class NLPProcessorSingleton:
    """Singleton wrapper for NLP processor to ensure only one instance loads models"""
    
    @staticmethod
    def get_instance(config):
        """Get the singleton NLP processor instance"""
        global _nlp_instance
        
        if _nlp_instance is None:
            with _nlp_lock:
                if _nlp_instance is None:
                    _nlp_instance = NLPProcessor(config)
        
        return _nlp_instance
    
    @staticmethod
    def reset():
        """Reset the singleton (mainly for testing)"""
        global _nlp_instance
        with _nlp_lock:
            _nlp_instance = None
