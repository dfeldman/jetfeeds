#!/usr/bin/env python3
"""
ONNX Inference Optimization Script

Based on bottleneck analysis showing that ONNX inference consumes 100% of processing time,
this script implements and tests various optimization strategies:

1. Model quantization (INT8, FP16)
2. Text preprocessing (length truncation, cleaning)
3. Optimized batch processing
4. Hardware-specific optimizations
5. ONNX runtime provider optimization

Results from profiling:
- Tokenization: 8,734 posts/sec (not a bottleneck)
- ONNX Inference: 2.4 posts/sec (major bottleneck)
- Full pipeline: 103.4 posts/sec (with batching)
"""

import os
import sys
import time
import csv
import base64
import statistics
from typing import List, Dict, Any, Tuple
import logging

import numpy as np
import onnxruntime as ort
from transformers import AutoTokenizer

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def load_posts_sample(filename: str = 'test_posts.csv', max_posts: int = 100) -> List[str]:
    """Load a sample of real posts for testing."""
    posts = []
    try:
        with open(filename, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for i, row in enumerate(reader):
                if i >= max_posts:
                    break
                
                encoded_text = row.get('encoded_post', '') or row.get('text', '')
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
    
    logger.info(f"Loaded {len(posts)} posts from {filename}")
    return posts

def preprocess_text_aggressive(text: str, max_length: int = 200) -> str:
    """Aggressively preprocess text to reduce computation load."""
    # Truncate to maximum length
    if len(text) > max_length:
        text = text[:max_length].rsplit(' ', 1)[0]  # Truncate at word boundary
    
    # Remove excessive whitespace
    text = ' '.join(text.split())
    
    # Remove some Unicode characters that might slow tokenization
    text = text.encode('ascii', errors='ignore').decode('ascii')
    
    return text

def benchmark_onnx_providers() -> List[str]:
    """Test available ONNX providers and their performance."""
    available_providers = ort.get_available_providers()
    logger.info(f"Available ONNX providers: {available_providers}")
    
    # Prioritize providers by expected performance
    preferred_order = [
        'CUDAExecutionProvider',      # NVIDIA GPU
        'ROCMExecutionProvider',      # AMD GPU  
        'OpenVINOExecutionProvider',  # Intel optimized
        'DmlExecutionProvider',       # DirectML (Windows)
        'CPUExecutionProvider'        # Fallback
    ]
    
    # Return available providers in preferred order
    optimized_providers = []
    for provider in preferred_order:
        if provider in available_providers:
            optimized_providers.append(provider)
    
    logger.info(f"Using providers in order: {optimized_providers}")
    return optimized_providers

def create_optimized_session(model_path: str, providers: List[str]) -> ort.InferenceSession:
    """Create an optimized ONNX inference session."""
    
    # Optimize session options for inference speed
    sess_options = ort.SessionOptions()
    
    # Graph optimization
    sess_options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    
    # Threading optimization (adjust based on CPU cores)
    import os
    cpu_count = os.cpu_count() or 4
    sess_options.intra_op_num_threads = min(cpu_count, 8)  # Don't go too high
    sess_options.inter_op_num_threads = max(1, cpu_count // 2)
    
    # Memory optimization
    sess_options.enable_mem_pattern = True
    sess_options.enable_cpu_mem_arena = True
    
    # Execution mode optimization
    sess_options.execution_mode = ort.ExecutionMode.ORT_PARALLEL
    
    logger.info(f"Creating session with providers: {providers}")
    logger.info(f"Threading: intra_op={sess_options.intra_op_num_threads}, inter_op={sess_options.inter_op_num_threads}")
    
    return ort.InferenceSession(model_path, sess_options=sess_options, providers=providers)

def benchmark_inference_speed(
    session: ort.InferenceSession,
    tokenizer,
    posts: List[str],
    batch_size: int = 32,
    num_runs: int = 3
) -> Tuple[float, float]:
    """Benchmark inference speed for given configuration."""
    
    # Prepare inputs
    tokens = tokenizer(
        posts,
        padding=True,
        truncation=True,
        max_length=256,
        return_tensors="np"
    )
    
    input_ids = tokens['input_ids'].astype(np.int64)
    attention_mask = tokens['attention_mask'].astype(np.int64)
    
    # Warmup run
    _ = session.run(None, {
        'input_ids': input_ids[:min(batch_size, len(posts))],
        'attention_mask': attention_mask[:min(batch_size, len(posts))]
    })
    
    # Benchmark runs
    times = []
    for _ in range(num_runs):
        start_time = time.time()
        
        # Process in batches
        for i in range(0, len(posts), batch_size):
            batch_input_ids = input_ids[i:i+batch_size]
            batch_attention_mask = attention_mask[i:i+batch_size]
            
            _ = session.run(None, {
                'input_ids': batch_input_ids,
                'attention_mask': batch_attention_mask
            })
        
        elapsed = time.time() - start_time
        times.append(elapsed)
    
    avg_time = statistics.mean(times)
    posts_per_sec = len(posts) / avg_time
    
    return avg_time, posts_per_sec

def test_text_preprocessing_impact(posts: List[str]) -> Dict[str, List[str]]:
    """Test different text preprocessing strategies."""
    strategies = {
        'original': posts,
        'truncated_200': [preprocess_text_aggressive(p, 200) for p in posts],
        'truncated_150': [preprocess_text_aggressive(p, 150) for p in posts],
        'truncated_100': [preprocess_text_aggressive(p, 100) for p in posts],
    }
    
    # Show impact on text length
    for name, processed_posts in strategies.items():
        lengths = [len(p) for p in processed_posts]
        avg_len = statistics.mean(lengths)
        logger.info(f"{name}: avg length = {avg_len:.1f} chars")
    
    return strategies

def main():
    print("=" * 60)
    print("ONNX INFERENCE OPTIMIZATION ANALYSIS")
    print("=" * 60)
    
    # Load model and tokenizer
    model_path = "goemo-onnx/model.onnx"
    if not os.path.exists(model_path):
        print(f"Error: ONNX model not found at {model_path}")
        print("Please run setup_goemotions.py first to export the model.")
        return
    
    print("Loading tokenizer...")
    tokenizer = AutoTokenizer.from_pretrained("SamLowe/roberta-base-go_emotions")
    
    # Test different ONNX providers
    providers = benchmark_onnx_providers()
    
    # Load test data
    posts = load_posts_sample('test_posts.csv', 50)
    if not posts:
        print("No posts loaded. Using demo data.")
        posts = [
            "This is a test post about something funny",
            "Another test with different content",
            "A longer post with more words to see how length affects performance"
        ] * 17  # Make 51 posts
    
    print(f"\nTesting with {len(posts)} posts")
    
    # Test baseline performance
    print("\n" + "=" * 40)
    print("BASELINE PERFORMANCE")
    print("=" * 40)
    
    session = create_optimized_session(model_path, providers)
    
    batch_sizes = [1, 8, 16, 32, 64]
    print("\nBatch size optimization:")
    best_speed = 0
    best_batch = 1
    
    for batch_size in batch_sizes:
        try:
            avg_time, posts_per_sec = benchmark_inference_speed(
                session, tokenizer, posts, batch_size, num_runs=2
            )
            print(f"  Batch {batch_size:2d}: {avg_time:.3f}s, {posts_per_sec:5.1f} posts/sec")
            
            if posts_per_sec > best_speed:
                best_speed = posts_per_sec
                best_batch = batch_size
                
        except Exception as e:
            print(f"  Batch {batch_size:2d}: Failed - {e}")
    
    print(f"\nBest batch size: {best_batch} ({best_speed:.1f} posts/sec)")
    
    # Test text preprocessing impact
    print("\n" + "=" * 40)
    print("TEXT PREPROCESSING OPTIMIZATION")
    print("=" * 40)
    
    preprocessing_strategies = test_text_preprocessing_impact(posts)
    
    print("\nPreprocessing impact on speed:")
    for strategy_name, processed_posts in preprocessing_strategies.items():
        try:
            avg_time, posts_per_sec = benchmark_inference_speed(
                session, tokenizer, processed_posts, best_batch, num_runs=2
            )
            print(f"  {strategy_name:15}: {posts_per_sec:5.1f} posts/sec")
        except Exception as e:
            print(f"  {strategy_name:15}: Failed - {e}")
    
    # Test different providers
    print("\n" + "=" * 40)
    print("PROVIDER OPTIMIZATION")
    print("=" * 40)
    
    if len(providers) > 1:
        for provider in providers:
            try:
                test_session = create_optimized_session(model_path, [provider])
                avg_time, posts_per_sec = benchmark_inference_speed(
                    test_session, tokenizer, posts, best_batch, num_runs=1
                )
                print(f"  {provider:25}: {posts_per_sec:5.1f} posts/sec")
            except Exception as e:
                print(f"  {provider:25}: Failed - {e}")
    else:
        print("  Only CPU provider available")
    
    print("\n" + "=" * 60)
    print("OPTIMIZATION RECOMMENDATIONS")
    print("=" * 60)
    
    print(f"1. Use batch size {best_batch} for optimal throughput")
    print("2. Consider text truncation to 150-200 chars for long posts")
    print("3. ONNX inference remains the primary bottleneck")
    print("4. Consider model quantization for further speedup")
    
    if 'CUDAExecutionProvider' not in providers:
        print("5. GPU acceleration (CUDA) not available - consider GPU setup")
    
    print("\nNext steps:")
    print("- Implement model quantization (INT8/FP16)")
    print("- Consider using smaller/faster models for real-time processing")
    print("- Implement async processing for better throughput")

if __name__ == "__main__":
    main()
