#!/usr/bin/env python3
"""
Analyze post characteristics to understand performance differences.
"""

import csv
import base64
import statistics
import time
from typing import List
from goemotions import GoEmotionsONNX

def analyze_post_characteristics(csv_file: str, max_posts: int = 100):
    """Analyze the characteristics of posts in a CSV file."""
    posts = []
    
    try:
        with open(csv_file, 'r', encoding='utf-8') as f:
            reader = csv.reader(f)
            header = next(reader)  # Skip header
            
            for i, row in enumerate(reader):
                if i >= max_posts:
                    break
                
                encoded_post = row[0]
                try:
                    decoded = base64.b64decode(encoded_post).decode('utf-8')
                    posts.append(decoded)
                except Exception as e:
                    print(f"Failed to decode post {i}: {e}")
        
        if not posts:
            print(f"No valid posts found in {csv_file}")
            return
        
        # Analyze characteristics
        lengths = [len(post) for post in posts]
        word_counts = [len(post.split()) for post in posts]
        
        print(f"Analysis of {len(posts)} posts from {csv_file}:")
        print(f"Character length - Min: {min(lengths)}, Max: {max(lengths)}, Avg: {statistics.mean(lengths):.1f}, Median: {statistics.median(lengths)}")
        print(f"Word count - Min: {min(word_counts)}, Max: {max(word_counts)}, Avg: {statistics.mean(word_counts):.1f}, Median: {statistics.median(word_counts)}")
        
        # Show some examples
        print(f"\nSample posts:")
        for i, post in enumerate(posts[:5]):
            print(f"{i+1}. ({len(post)} chars, {len(post.split())} words): {post[:100]}{'...' if len(post) > 100 else ''}")
        
        # Test processing speed
        print(f"\nTesting processing speed...")
        model = GoEmotionsONNX()
        
        # Test with different batch sizes
        batch_sizes = [1, 8, 32, 64, 128]
        test_posts = posts[:min(64, len(posts))]  # Use up to 64 posts for testing
        
        for batch_size in batch_sizes:
            if len(test_posts) < batch_size:
                continue
                
            test_batch = test_posts[:batch_size]
            
            start_time = time.time()
            results = model.funniness_scores(test_batch)
            end_time = time.time()
            
            processing_time = end_time - start_time
            posts_per_second = len(test_batch) / processing_time
            
            print(f"Batch size {batch_size:3d}: {processing_time:.2f}s, {posts_per_second:.1f} posts/sec")
        
        return posts
        
    except FileNotFoundError:
        print(f"File {csv_file} not found")
        return None
    except Exception as e:
        print(f"Error analyzing {csv_file}: {e}")
        return None

def create_demo_posts():
    """Create demo posts similar to what we tested before."""
    return [
        "Why don't scientists trust atoms? Because they make up everything!",
        "I told my wife she was drawing her eyebrows too high. She looked surprised.",
        "The weather is nice today.",
        "I'm feeling sad about the situation.",
        "My code finally works! I'm so excited!",
        "Parallel lines have so much in common. It's a shame they'll never meet.",
        "Time flies like an arrow. Fruit flies like a banana.",
        "I'm reading a book about anti-gravity. It's impossible to put down!",
        "Today was a normal day at work.",
        "Hello world, this is a test message.",
    ]

def compare_post_types():
    """Compare demo posts vs real posts."""
    print("=" * 60)
    print("COMPARING DEMO POSTS VS REAL POSTS")
    print("=" * 60)
    
    # Analyze demo posts
    demo_posts = create_demo_posts()
    demo_lengths = [len(post) for post in demo_posts]
    demo_word_counts = [len(post.split()) for post in demo_posts]
    
    print(f"\nDemo posts ({len(demo_posts)} posts):")
    print(f"Character length - Min: {min(demo_lengths)}, Max: {max(demo_lengths)}, Avg: {statistics.mean(demo_lengths):.1f}")
    print(f"Word count - Min: {min(demo_word_counts)}, Max: {max(demo_word_counts)}, Avg: {statistics.mean(demo_word_counts):.1f}")
    
    # Test demo post speed
    print(f"\nTesting demo post speed:")
    model = GoEmotionsONNX()
    
    start_time = time.time()
    results = model.funniness_scores(demo_posts)
    end_time = time.time()
    
    processing_time = end_time - start_time
    posts_per_second = len(demo_posts) / processing_time
    print(f"Demo posts: {processing_time:.2f}s, {posts_per_second:.1f} posts/sec")
    
    # Analyze real posts if available
    real_files = ["test_posts.csv", "bluesky_10k_posts.csv"]
    for filename in real_files:
        try:
            print(f"\n" + "="*40)
            analyze_post_characteristics(filename, max_posts=50)
            break
        except:
            continue

if __name__ == "__main__":
    compare_post_types()
