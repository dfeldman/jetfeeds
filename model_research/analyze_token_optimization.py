#!/usr/bin/env python3
"""
Smart text preprocessing for GoEmotions to handle multilingual token explosion.
"""

import time
from typing import List
from transformers import AutoTokenizer
from goemotions import GoEmotionsONNX
import csv
import base64

def smart_truncate_for_tokens(text: str, tokenizer, max_tokens: int = 128) -> str:
    """
    Truncate text to stay within token limit while preserving meaning.
    This is more precise than character-based truncation.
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
        tokens = tokenizer(truncated, truncation=False, padding=False, return_tensors=None)
        
        if len(tokens['input_ids']) <= max_tokens:
            best_length = mid
            left = mid + 1
        else:
            right = mid - 1
    
    return text[:best_length]

def analyze_token_aware_optimization():
    """Test token-aware preprocessing vs simple character truncation."""
    
    # Load tokenizer and model
    tokenizer = AutoTokenizer.from_pretrained("SamLowe/roberta-base-go_emotions")
    model = GoEmotionsONNX()
    
    # Load test posts
    posts = []
    with open('test_posts.csv', 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for i, row in enumerate(reader):
            if i >= 50:  # Test with 50 posts
                break
            encoded_text = row.get('encoded_post', '')
            if encoded_text:
                try:
                    decoded_text = base64.b64decode(encoded_text.encode('utf-8')).decode('utf-8')
                    posts.append(decoded_text)
                except:
                    continue
    
    print(f"Testing with {len(posts)} posts")
    print("=" * 60)
    
    # Test strategies
    strategies = {
        "Original": lambda p: p,
        "Char truncate 100": lambda p: p[:100],
        "Char truncate 150": lambda p: p[:150], 
        "Token truncate 64": lambda p: smart_truncate_for_tokens(p, tokenizer, 64),
        "Token truncate 96": lambda p: smart_truncate_for_tokens(p, tokenizer, 96),
        "Token truncate 128": lambda p: smart_truncate_for_tokens(p, tokenizer, 128),
    }
    
    for name, strategy in strategies.items():
        print(f"\nTesting: {name}")
        
        # Apply strategy
        processed_posts = [strategy(post) for post in posts]
        
        # Analyze token statistics
        token_counts = []
        for post in processed_posts:
            tokens = tokenizer(post, truncation=False, padding=False, return_tensors=None)
            token_counts.append(len(tokens['input_ids']))
        
        avg_tokens = sum(token_counts) / len(token_counts)
        max_tokens = max(token_counts)
        
        # Time the processing
        start_time = time.time()
        results = model.funniness_scores(processed_posts)
        end_time = time.time()
        
        processing_time = end_time - start_time
        posts_per_sec = len(posts) / processing_time
        
        print(f"  Avg tokens: {avg_tokens:.1f}, Max tokens: {max_tokens}")
        print(f"  Time: {processing_time:.2f}s, Speed: {posts_per_sec:.1f} posts/sec")
        
        # Show a few examples of what got truncated
        for i in range(min(3, len(posts))):
            if len(processed_posts[i]) < len(posts[i]):
                print(f"  Example {i+1}: {len(posts[i])} chars → {len(processed_posts[i])} chars")
                original_tokens = len(tokenizer(posts[i], truncation=False, padding=False, return_tensors=None)['input_ids'])
                new_tokens = len(tokenizer(processed_posts[i], truncation=False, padding=False, return_tensors=None)['input_ids'])
                print(f"    Tokens: {original_tokens} → {new_tokens}")

if __name__ == "__main__":
    analyze_token_aware_optimization()
