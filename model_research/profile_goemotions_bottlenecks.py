#!/usr/bin/env python3
"""
Profile GoEmotions processing to identify bottlenecks between tokenization and inference.
"""

import time
import csv
import base64
import logging
import numpy as np
from typing import List, Tuple
import cProfile
import pstats
import io
from transformers import AutoTokenizer

from goemotions import GoEmotionsONNX

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def load_posts_from_csv(filename: str, max_posts: int = 100) -> List[str]:
    """Load and decode posts from CSV file."""
    posts = []
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if i >= max_posts:
                    break
                
                # Decode base64 content
                encoded_text = row.get('text', '')
                if encoded_text:
                    try:
                        decoded_text = base64.b64decode(encoded_text.encode('utf-8')).decode('utf-8')
                        posts.append(decoded_text)
                    except Exception as e:
                        logger.warning(f"Failed to decode post {i}: {e}")
                        continue
    except FileNotFoundError:
        logger.error(f"File {filename} not found")
        return []
    
    return posts

def profile_tokenization_only(posts: List[str]) -> Tuple[float, List]:
    """Profile just the tokenization step."""
    tokenizer = AutoTokenizer.from_pretrained('monologg/bert-base-cased-goemotions-original')
    
    start_time = time.time()
    tokenized_results = []
    
    for post in posts:
        # Tokenize with padding and truncation
        tokens = tokenizer(
            post,
            padding='max_length',
            truncation=True,
            max_length=512,
            return_tensors='np'
        )
        tokenized_results.append(tokens)
    
    tokenization_time = time.time() - start_time
    return tokenization_time, tokenized_results

def profile_inference_only(tokenized_inputs: List, analyzer: GoEmotionsONNX) -> float:
    """Profile just the ONNX inference step."""
    start_time = time.time()
    
    for tokens in tokenized_inputs:
        # Run inference directly on tokenized input
        input_ids = tokens['input_ids']
        attention_mask = tokens['attention_mask']
        
        ort_inputs = {
            'input_ids': input_ids,
            'attention_mask': attention_mask
        }
        
        # Run ONNX inference
        outputs = analyzer.session.run(None, ort_inputs)
    
    inference_time = time.time() - start_time
    return inference_time

def profile_batch_tokenization(posts: List[str], batch_size: int) -> Tuple[float, List]:
    """Profile batch tokenization."""
    tokenizer = AutoTokenizer.from_pretrained('monologg/bert-base-cased-goemotions-original')
    
    start_time = time.time()
    all_tokens = []
    
    for i in range(0, len(posts), batch_size):
        batch = posts[i:i + batch_size]
        
        # Batch tokenize
        tokens = tokenizer(
            batch,
            padding='max_length',
            truncation=True,
            max_length=512,
            return_tensors='np'
        )
        all_tokens.append(tokens)
    
    batch_tokenization_time = time.time() - start_time
    return batch_tokenization_time, all_tokens

def profile_batch_inference(batch_tokens: List, analyzer: GoEmotionsONNX) -> float:
    """Profile batch ONNX inference."""
    start_time = time.time()
    
    for tokens in batch_tokens:
        input_ids = tokens['input_ids']
        attention_mask = tokens['attention_mask']
        
        ort_inputs = {
            'input_ids': input_ids,
            'attention_mask': attention_mask
        }
        
        # Run batch inference
        outputs = analyzer.session.run(None, ort_inputs)
    
    batch_inference_time = time.time() - start_time
    return batch_inference_time

def analyze_post_characteristics(posts: List[str]) -> dict:
    """Analyze characteristics that might affect processing speed."""
    char_lengths = [len(post) for post in posts]
    word_counts = [len(post.split()) for post in posts]
    
    # Check for special characters, emojis, etc.
    unicode_counts = []
    ascii_counts = []
    
    for post in posts:
        unicode_count = sum(1 for char in post if ord(char) > 127)
        ascii_count = len(post) - unicode_count
        unicode_counts.append(unicode_count)
        ascii_counts.append(ascii_count)
    
    return {
        'char_length': {
            'min': min(char_lengths),
            'max': max(char_lengths),
            'avg': np.mean(char_lengths),
            'std': np.std(char_lengths)
        },
        'word_count': {
            'min': min(word_counts),
            'max': max(word_counts),
            'avg': np.mean(word_counts),
            'std': np.std(word_counts)
        },
        'unicode_chars': {
            'min': min(unicode_counts),
            'max': max(unicode_counts),
            'avg': np.mean(unicode_counts),
            'std': np.std(unicode_counts)
        },
        'ascii_chars': {
            'min': min(ascii_counts),
            'max': max(ascii_counts),
            'avg': np.mean(ascii_counts),
            'std': np.std(ascii_counts)
        }
    }

def main():
    print("=" * 60)
    print("GOEMOTIONS PERFORMANCE BOTTLENECK ANALYSIS")
    print("=" * 60)
    
    # Load different datasets
    datasets = {
        'Demo Posts': [
            "This is hilarious! 😂",
            "I'm so happy today!",
            "What a terrible day...",
            "This movie is amazing!",
            "I can't stop laughing",
            "Feeling really sad right now",
            "Best joke ever told!",
            "This is absolutely ridiculous",
            "Having such a great time!",
            "Worst experience of my life"
        ],
        'Real Posts (50)': load_posts_from_csv('test_posts.csv', 50),
        'Real Posts (100)': load_posts_from_csv('test_posts.csv', 100)
    }
    
    # Remove empty datasets
    datasets = {name: posts for name, posts in datasets.items() if posts}
    
    # Initialize analyzer
    analyzer = GoEmotionsONNX()
    
    for dataset_name, posts in datasets.items():
        print(f"\n{'='*40}")
        print(f"ANALYZING: {dataset_name} ({len(posts)} posts)")
        print(f"{'='*40}")
        
        # Analyze post characteristics
        stats = analyze_post_characteristics(posts)
        print(f"\nPost Characteristics:")
        print(f"  Character length: {stats['char_length']['avg']:.1f} ± {stats['char_length']['std']:.1f}")
        print(f"  Word count: {stats['word_count']['avg']:.1f} ± {stats['word_count']['std']:.1f}")
        print(f"  Unicode chars: {stats['unicode_chars']['avg']:.1f} ± {stats['unicode_chars']['std']:.1f}")
        print(f"  ASCII chars: {stats['ascii_chars']['avg']:.1f} ± {stats['ascii_chars']['std']:.1f}")
        
        # Profile individual steps
        print(f"\nProfiling Individual Processing:")
        
        # 1. Individual tokenization
        tokenization_time, tokenized_inputs = profile_tokenization_only(posts)
        print(f"  Tokenization only: {tokenization_time:.3f}s ({len(posts)/tokenization_time:.1f} posts/sec)")
        
        # 2. Individual inference
        inference_time = profile_inference_only(tokenized_inputs, analyzer)
        print(f"  Inference only: {inference_time:.3f}s ({len(posts)/inference_time:.1f} posts/sec)")
        
        # 3. Full pipeline (for comparison)
        start_time = time.time()
        results = analyzer.funniness_scores(posts)
        full_time = time.time() - start_time
        print(f"  Full pipeline: {full_time:.3f}s ({len(posts)/full_time:.1f} posts/sec)")
        
        # Test batch processing if we have enough posts
        if len(posts) >= 16:
            print(f"\nBatch Processing Analysis:")
            for batch_size in [8, 16, 32]:
                if batch_size <= len(posts):
                    # Batch tokenization
                    batch_tok_time, batch_tokens = profile_batch_tokenization(posts[:batch_size*4], batch_size)
                    print(f"  Batch tokenization (size {batch_size}): {batch_tok_time:.3f}s ({(batch_size*4)/batch_tok_time:.1f} posts/sec)")
                    
                    # Batch inference
                    batch_inf_time = profile_batch_inference(batch_tokens, analyzer)
                    print(f"  Batch inference (size {batch_size}): {batch_inf_time:.3f}s ({(batch_size*4)/batch_inf_time:.1f} posts/sec)")
        
        print(f"\nBottleneck Analysis:")
        total_individual = tokenization_time + inference_time
        tokenization_pct = (tokenization_time / total_individual) * 100
        inference_pct = (inference_time / total_individual) * 100
        
        print(f"  Tokenization: {tokenization_pct:.1f}% of processing time")
        print(f"  Inference: {inference_pct:.1f}% of processing time")
        
        if tokenization_pct > 60:
            print(f"  → Tokenization is the bottleneck!")
        elif inference_pct > 60:
            print(f"  → ONNX inference is the bottleneck!")
        else:
            print(f"  → Processing time is relatively balanced")

if __name__ == "__main__":
    main()
