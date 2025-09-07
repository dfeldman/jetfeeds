#!/usr/bin/env python3
"""
Performance testing script for GoEmotions batch optimization.

This script tests different batch sizes to find the optimal configuration
for maximum throughput.
"""

import time
import logging
import os
from typing import List, Dict
from goemotions import GoEmotionsONNX

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def create_test_posts(count: int = 200) -> List[str]:
    """Create test posts for performance testing."""
    test_posts = [
        "This is a funny joke about cats and dogs!",
        "I love sunny days and beautiful weather.",
        "Why did the chicken cross the road? To get to the other side!",
        "Working from home has its challenges but also benefits.",
        "The quick brown fox jumps over the lazy dog.",
        "Machine learning is transforming how we analyze text.",
        "I can't believe it's already Friday! Time flies so fast.",
        "Coffee is essential for my morning productivity.",
        "The sunset tonight was absolutely breathtaking.",
        "Technology continues to evolve at an incredible pace.",
    ]
    
    # Repeat and vary to create the desired count
    result = []
    for i in range(count):
        base_post = test_posts[i % len(test_posts)]
        # Add some variation
        result.append(f"{base_post} #{i}")
    
    return result

def test_batch_performance(model: GoEmotionsONNX, posts: List[str], batch_sizes: List[int]) -> Dict[int, float]:
    """Test different batch sizes and return posts/second for each."""
    results = {}
    
    logger.info(f"Testing batch performance with {len(posts)} posts")
    logger.info(f"Batch sizes to test: {batch_sizes}")
    
    for batch_size in batch_sizes:
        logger.info(f"\nTesting batch size: {batch_size}")
        
        start_time = time.time()
        
        # Process all posts with this batch size
        for i in range(0, len(posts), batch_size):
            batch = posts[i:i + batch_size]
            try:
                # Just test the funniness scoring (main bottleneck)
                _ = model.funniness_scores(batch)
            except Exception as e:
                logger.error(f"Error with batch size {batch_size}: {e}")
                results[batch_size] = 0.0
                break
        else:
            # Calculate performance
            total_time = time.time() - start_time
            posts_per_second = len(posts) / total_time
            results[batch_size] = posts_per_second
            
            logger.info(f"Batch size {batch_size}: {total_time:.2f}s total, {posts_per_second:.1f} posts/sec")
    
    return results

def find_optimal_batch_size():
    """Find the optimal batch size for the current system."""
    logger.info("=== GoEmotions Batch Size Optimization ===")
    
    # Initialize model
    try:
        model = GoEmotionsONNX()
    except Exception as e:
        logger.error(f"Failed to load model: {e}")
        return
    
    # Create test data
    test_posts = create_test_posts(400)  # Use 400 posts for good measurement
    
    # Test different batch sizes
    batch_sizes = [16, 32, 64, 128, 256, 512]
    
    # Add system-specific batch sizes
    cpu_count = os.cpu_count() or 4
    if cpu_count >= 8:
        batch_sizes.extend([768, 1024])  # Test larger sizes on powerful systems
    
    batch_sizes = sorted(set(batch_sizes))  # Remove duplicates and sort
    
    results = test_batch_performance(model, test_posts, batch_sizes)
    
    # Find optimal batch size
    if results:
        best_batch_size = max(results.keys(), key=lambda k: results[k])
        best_performance = results[best_batch_size]
        
        logger.info("\n=== RESULTS ===")
        logger.info("Batch Size | Posts/Second")
        logger.info("-" * 25)
        
        for batch_size in sorted(results.keys()):
            perf = results[batch_size]
            marker = " *** OPTIMAL ***" if batch_size == best_batch_size else ""
            logger.info(f"{batch_size:8d}   | {perf:8.1f}{marker}")
        
        logger.info(f"\nOptimal batch size: {best_batch_size}")
        logger.info(f"Best performance: {best_performance:.1f} posts/second")
        
        # Provide recommendations
        logger.info(f"\nRecommendations:")
        logger.info(f"- Use batch_size = {best_batch_size} in your analysis scripts")
        logger.info(f"- For smaller datasets (<100 posts), use batch_size = {min(64, best_batch_size)}")
        logger.info(f"- For large datasets (>1000 posts), use batch_size = {best_batch_size}")
        
        return best_batch_size
    else:
        logger.error("No successful batch size tests!")
        return None

def test_memory_usage():
    """Test memory usage with different batch sizes."""
    try:
        import psutil
        import os
        
        process = psutil.Process(os.getpid())
        
        logger.info("\n=== Memory Usage Test ===")
        
        model = GoEmotionsONNX()
        test_posts = create_test_posts(100)
        
        # Measure baseline memory
        baseline_memory = process.memory_info().rss / 1024 / 1024  # MB
        logger.info(f"Baseline memory: {baseline_memory:.1f} MB")
        
        for batch_size in [32, 128, 512]:
            try:
                _ = model.funniness_scores(test_posts[:batch_size])
                current_memory = process.memory_info().rss / 1024 / 1024  # MB
                memory_increase = current_memory - baseline_memory
                logger.info(f"Batch size {batch_size}: {current_memory:.1f} MB ({memory_increase:+.1f} MB)")
            except Exception as e:
                logger.error(f"Memory test failed for batch size {batch_size}: {e}")
    
    except ImportError:
        logger.warning("psutil not available, skipping memory test")

if __name__ == "__main__":
    find_optimal_batch_size()
    test_memory_usage()
