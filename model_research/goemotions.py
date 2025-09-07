# goemotions.py
"""
GoEmotions ONNX module for emotion analysis focusing on humor detection.

This module uses the SamLowe/roberta-base-go_emotions model exported to ONNX
for CPU-optimized inference. It analyzes text for various emotions and computes
a "funniness" score based on a weighted combination of amusement, joy, surprise,
and excitement.

Usage:
    from goemotions import GoEmotionsONNX
    
    model = GoEmotionsONNX()
    result = model.funniness_score("Why don't scientists trust atoms? Because they make up everything!")
    print(f"Funniness score: {result['score']:.3f}")
"""

from __future__ import annotations
import os
import re
from typing import Iterable, List, Dict, Any, Optional
import logging

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer, AutoConfig

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import improved humor detector
try:
    from improved_humor_detector import ImprovedHumorDetector
    IMPROVED_HUMOR_AVAILABLE = True
except ImportError:
    logger.warning("Improved humor detector not available - using basic GoEmotions only")
    IMPROVED_HUMOR_AVAILABLE = False

# ---------- Config ----------
MODEL_ID = "SamLowe/roberta-base-go_emotions"
ONNX_DIR = "goemo-onnx"          # folder created by optimum export
ONNX_PATH = f"{ONNX_DIR}/model.onnx"
MAX_LEN = 256

# Funniness blend - weights for different emotions that contribute to humor
# Adjusted based on model behavior analysis
EMO_WEIGHTS = {
    "amusement": 0.40,    # Primary humor indicator (reduced weight)
    "joy": 0.25,          # Positive emotional response
    "surprise": 0.20,     # Element of unexpectedness (increased)
    "excitement": 0.10,   # Energetic response (increased)
    "realization": 0.05,  # "Aha" moment in jokes
}

# Performance optimization settings
MAX_TOKENS_DEFAULT = 128  # Optimal balance of speed vs content preservation
TOKEN_TRUNCATION_ENABLED = True  # Enable token-aware preprocessing

# Performance optimization settings
MAX_TOKENS_DEFAULT = 128  # Optimal balance of speed vs content preservation
TOKEN_TRUNCATION_ENABLED = True  # Enable token-aware preprocessing

# All 28 GoEmotions labels for reference
GOEMOTIONS_LABELS = [
    "admiration", "amusement", "anger", "annoyance", "approval", "caring",
    "confusion", "curiosity", "desire", "disappointment", "disapproval",
    "disgust", "embarrassment", "excitement", "fear", "gratitude", "grief",
    "joy", "love", "nervousness", "optimism", "pride", "realization",
    "relief", "remorse", "sadness", "surprise", "neutral"
]

# ---------- Text preprocessing ----------
_URL_RE = re.compile(r"https?://\S+")
_SPACE_RE = re.compile(r"\s+")

def normalize_text(text: str) -> str:
    """Normalize text for emotion analysis."""
    if not text:
        return ""
    
    t = text.strip()
    # Replace URLs with a token
    t = _URL_RE.sub(" <URL> ", t)
    # Normalize whitespace
    t = _SPACE_RE.sub(" ", t)
    # Truncate very long texts
    return t[:512]

# ---------- ONNX Runtime setup ----------
def _get_providers() -> list[str]:
    """Get available ONNX Runtime providers, preferring CPU for this implementation."""
    available = ort.get_available_providers()
    # For CPU-only deployment
    if "CPUExecutionProvider" in available:
        return ["CPUExecutionProvider"]
    return available

def load_onnx_session(model_path: str) -> ort.InferenceSession:
    """Load ONNX model with optimized session options for maximum performance."""
    if not os.path.exists(model_path):
        raise FileNotFoundError(
            f"ONNX model not found at {model_path}. "
            f"Please export the model first using: "
            f"optimum-cli export onnx --model {MODEL_ID} --task text-classification {ONNX_DIR}"
        )
    
    # Configure session options for maximum CPU performance
    session_options = ort.SessionOptions()
    
    # Increase thread count for better CPU utilization
    cpu_count = os.cpu_count() or 4
    session_options.intra_op_num_threads = cpu_count  # Use all available cores
    session_options.inter_op_num_threads = min(4, cpu_count // 2)  # Conservative inter-op
    
    # Enable optimizations
    session_options.execution_mode = ort.ExecutionMode.ORT_PARALLEL  # Parallel execution
    session_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    
    # Enable memory optimizations
    session_options.enable_mem_pattern = True
    session_options.enable_cpu_mem_arena = True
    
    providers = _get_providers()
    logger.info(f"Loading ONNX model with providers: {providers}")
    logger.info(f"Threading: intra_op={session_options.intra_op_num_threads}, inter_op={session_options.inter_op_num_threads}")
    
    return ort.InferenceSession(
        model_path, 
        sess_options=session_options, 
        providers=providers
    )

def load_tokenizer_and_labels():
    """Load tokenizer and label mappings from the HuggingFace model."""
    try:
        tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, use_fast=True)
        config = AutoConfig.from_pretrained(MODEL_ID)
        
        # Extract label mappings
        if hasattr(config, 'id2label') and config.id2label:
            if isinstance(config.id2label, dict):
                id2label = {int(k): v for k, v in config.id2label.items()}
            else:
                id2label = config.id2label
        else:
            # Fallback to default GoEmotions labels
            id2label = {i: label for i, label in enumerate(GOEMOTIONS_LABELS)}
        
        label2id = {v.lower(): k for k, v in id2label.items()}
        
        return tokenizer, id2label, label2id
    
    except Exception as e:
        logger.error(f"Failed to load tokenizer and labels: {e}")
        raise

# ---------- Tokenization for ONNX ----------
def tokenize_for_onnx(tokenizer, texts: List[str]) -> Dict[str, np.ndarray]:
    """Tokenize texts and return numpy arrays suitable for ONNX inference."""
    encoded = tokenizer(
        texts,
        padding=True,
        truncation=True,
        max_length=MAX_LEN,
        return_tensors="np",
    )
    
    # Prepare inputs for ONNX (RoBERTa typically needs input_ids and attention_mask)
    inputs = {
        "input_ids": encoded["input_ids"].astype(np.int64),
        "attention_mask": encoded["attention_mask"].astype(np.int64),
    }
    
    # Include token_type_ids if present (though RoBERTa usually doesn't use them)
    if "token_type_ids" in encoded:
        inputs["token_type_ids"] = encoded["token_type_ids"].astype(np.int64)
    
    return inputs

# ---------- Activation functions ----------
def sigmoid(x: np.ndarray) -> np.ndarray:
    """Stable sigmoid implementation."""
    # Clip to prevent overflow
    x = np.clip(x, -250, 250)
    return 1.0 / (1.0 + np.exp(-x))

def smart_truncate_for_tokens(text: str, tokenizer, max_tokens: int = MAX_TOKENS_DEFAULT) -> str:
    """
    Truncate text to stay within token limit while preserving meaning.
    
    This is more precise than character-based truncation and handles multilingual
    text properly by limiting the actual token count that affects inference speed.
    
    Args:
        text: Input text to potentially truncate
        tokenizer: HuggingFace tokenizer instance
        max_tokens: Maximum number of tokens to allow
        
    Returns:
        Truncated text that stays within token limit
    """
    # Quick check: if text is short, likely no need to truncate
    if len(text) <= 100:
        return text
    
    # Tokenize to see actual token count
    tokens = tokenizer(text, truncation=False, padding=False, return_tensors=None)
    
    if len(tokens['input_ids']) <= max_tokens:
        return text
    
    # Binary search for optimal truncation point
    left, right = 0, len(text)
    best_length = 0
    
    while left <= right:
        mid = (left + right) // 2
        truncated = text[:mid]
        test_tokens = tokenizer(truncated, truncation=False, padding=False, return_tensors=None)
        
        if len(test_tokens['input_ids']) <= max_tokens:
            best_length = mid
            left = mid + 1
        else:
            right = mid - 1
    
    return text[:best_length]

# ---------- Main GoEmotions class ----------
class GoEmotionsONNX:
    """
    ONNX-based GoEmotions emotion analysis with focus on humor detection.
    
    This class loads a pre-exported ONNX model and provides methods to analyze
    text emotions and compute funniness scores.
    """
    
    def __init__(self, model_path: Optional[str] = None, enable_token_truncation: bool = TOKEN_TRUNCATION_ENABLED, max_tokens: int = MAX_TOKENS_DEFAULT, use_improved_humor: bool = True):
        """
        Initialize the GoEmotions ONNX model.
        
        Args:
            model_path: Path to the ONNX model file. If None, uses default path.
            enable_token_truncation: Whether to enable smart token-aware preprocessing for performance
            max_tokens: Maximum tokens per text when truncation is enabled
            use_improved_humor: Whether to use improved humor detection with pattern matching
        """
        self.model_path = model_path or ONNX_PATH
        self.enable_token_truncation = enable_token_truncation
        self.max_tokens = max_tokens
        self.use_improved_humor = use_improved_humor and IMPROVED_HUMOR_AVAILABLE
        
        # Load model and tokenizer
        self.session = load_onnx_session(self.model_path)
        self.tokenizer, self.id2label, self.label2id = load_tokenizer_and_labels()
        
        # Initialize improved humor detector if available
        if self.use_improved_humor:
            self.humor_detector = ImprovedHumorDetector()
            logger.info("Improved humor detection enabled")
        else:
            self.humor_detector = None
            if use_improved_humor and not IMPROVED_HUMOR_AVAILABLE:
                logger.warning("Improved humor detection requested but not available")
        
        # Cache emotion indices for funniness calculation
        self._emotion_indices = {}
        for emotion in EMO_WEIGHTS.keys():
            if emotion.lower() in self.label2id:
                self._emotion_indices[emotion] = self.label2id[emotion.lower()]
            else:
                logger.warning(f"Emotion '{emotion}' not found in model labels")
                
        if self.enable_token_truncation:
            logger.info(f"Token-aware preprocessing enabled (max {self.max_tokens} tokens)")
        
        # Validate that we have all required emotions
        missing_emotions = set(EMO_WEIGHTS.keys()) - set(self._emotion_indices.keys())
        if missing_emotions:
            logger.warning(f"Missing emotions in model (will use 0.0): {missing_emotions}")
            # Add missing emotions with index -1 (will be handled as 0.0)
            for emotion in missing_emotions:
                self._emotion_indices[emotion] = -1
        
        # Get input/output names from ONNX graph
        self.input_names = [inp.name for inp in self.session.get_inputs()]
        self.output_names = [out.name for out in self.session.get_outputs()]
        
        # Assume single output (logits)
        self.output_key = self.output_names[0] if self.output_names else "logits"
        
        logger.info(f"GoEmotions ONNX model loaded successfully")
        logger.info(f"Input names: {self.input_names}")
        logger.info(f"Output names: {self.output_names}")
        logger.info(f"Number of labels: {len(self.id2label)}")
    
    def _run_inference(self, texts: List[str]) -> np.ndarray:
        """Run ONNX inference on a batch of texts."""
        # Apply token-aware preprocessing if enabled
        if self.enable_token_truncation:
            processed_texts = [smart_truncate_for_tokens(text, self.tokenizer, self.max_tokens) for text in texts]
        else:
            processed_texts = texts
            
        # Normalize and tokenize texts
        normalized_texts = [normalize_text(text) for text in processed_texts]
        inputs = tokenize_for_onnx(self.tokenizer, normalized_texts)
        
        # Prepare feed dictionary for ONNX session
        feed_dict = {}
        for input_name in self.input_names:
            if input_name in inputs:
                feed_dict[input_name] = inputs[input_name]
            else:
                # Handle potential name mismatches
                logger.warning(f"Input '{input_name}' not found in tokenized inputs")
        
        if not feed_dict:
            raise ValueError("No valid inputs found for ONNX model")
        
        # Run inference
        try:
            outputs = self.session.run([self.output_key], feed_dict)
            logits = outputs[0]  # Shape: [batch_size, num_labels]
            return logits
        except Exception as e:
            logger.error(f"ONNX inference failed: {e}")
            raise
    
    def get_emotion_probabilities(self, texts: List[str]) -> np.ndarray:
        """
        Get emotion probabilities for a batch of texts.
        
        Args:
            texts: List of text strings to analyze
            
        Returns:
            numpy array of shape [batch_size, num_emotions] with probabilities
        """
        logits = self._run_inference(texts)
        # Apply sigmoid for multi-label classification
        probabilities = sigmoid(logits)
        return probabilities
    
    def analyze_emotions(self, text: str) -> Dict[str, float]:
        """
        Analyze emotions for a single text.
        
        Args:
            text: Text to analyze
            
        Returns:
            Dictionary mapping emotion names to probabilities
        """
        probs = self.get_emotion_probabilities([text])[0]
        return {self.id2label[i]: float(prob) for i, prob in enumerate(probs)}
    
    def funniness_score(self, text: str) -> Dict[str, Any]:
        """
        Calculate funniness score for a single text.
        
        Args:
            text: Text to analyze for humor
            
        Returns:
            Dictionary with 'score' (float) and 'components' (dict of emotion scores)
        """
        return self.funniness_scores([text])[0]
    
    def funniness_scores(self, texts: Iterable[str]) -> List[Dict[str, Any]]:
        """
        Calculate funniness scores for multiple texts.
        
        Args:
            texts: Iterable of texts to analyze
            
        Returns:
            List of dictionaries, each with 'score' and 'components'
        """
        texts = list(texts)
        if not texts:
            return []
        
        # Get emotion probabilities
        probs = self.get_emotion_probabilities(texts)
        
        results = []
        for i, row in enumerate(probs):
            components = {}
            funniness_score = 0.0
            
            # Calculate weighted combination of humor-related emotions
            for emotion, weight in EMO_WEIGHTS.items():
                idx = self._emotion_indices[emotion]
                if idx == -1:  # Missing emotion
                    prob = 0.0
                else:
                    prob = float(row[idx])
                components[emotion] = prob
                funniness_score += weight * prob
            
            # Use improved humor detection if available
            if self.use_improved_humor and self.humor_detector:
                improved_result = self.humor_detector.improved_funniness_score(texts[i], components)
                results.append({
                    "score": max(0.0, min(1.0, improved_result['score'])),
                    "components": components,
                    "improved_features": improved_result.get('features', {}),
                    "original_score": improved_result.get('original_score', funniness_score),
                    "feature_score": improved_result.get('feature_score', 0.0)
                })
            else:
                # Fallback to basic GoEmotions scoring
                funniness_score = max(0.0, min(1.0, funniness_score))
                results.append({
                    "score": funniness_score,
                    "components": components
                })
        
        return results

# ---------- Utility functions ----------
def categorize_funniness(score: float) -> str:
    """Categorize funniness score into human-readable labels."""
    if score >= 0.15:  # Adjusted based on surprise-heavy jokes
        return "funny"
    elif score >= 0.05:  # Moderately humorous content
        return "maybe_funny"
    else:
        return "not_funny"

def setup_model_export():
    """
    Print instructions for exporting the model to ONNX format.
    This needs to be done once before using the module.
    """
    print("To use this module, first export the model to ONNX format:")
    print()
    print("1. Install required packages:")
    print("   pip install transformers optimum[onnxruntime] onnx onnxruntime")
    print()
    print("2. Export the model:")
    print(f"   optimum-cli export onnx --model {MODEL_ID} --task text-classification {ONNX_DIR}")
    print()
    print("3. The exported model will be available at:", ONNX_PATH)

# ---------- Demo function ----------
def demo():
    """Run a simple demonstration of the GoEmotions model."""
    try:
        model = GoEmotionsONNX()
        
        sample_texts = [
            "Why don't scientists trust atoms? Because they make up everything!",
            "I told my wife she was drawing her eyebrows too high. She looked surprised.",
            "The weather is nice today.",
            "I'm feeling sad about the situation.",
            "My code finally works! I'm so excited!",
            "Parallel lines have so much in common. It's a shame they'll never meet.",
        ]
        
        print("GoEmotions Funniness Analysis Demo")
        print("=" * 50)
        
        results = model.funniness_scores(sample_texts)
        
        for text, result in zip(sample_texts, results):
            score = result['score']
            category = categorize_funniness(score)
            components = result['components']
            
            print(f"\nText: {text}")
            print(f"Funniness Score: {score:.3f} ({category})")
            print(f"Components: {components}")
            print("-" * 50)
            
    except FileNotFoundError:
        print("ONNX model not found!")
        setup_model_export()

if __name__ == "__main__":
    demo()
