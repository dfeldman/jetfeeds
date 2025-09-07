#!/usr/bin/env python3
"""
Simple demo of the GoEmotions module.

This script demonstrates basic usage of the GoEmotions ONNX model
for emotion analysis and humor detection.

Usage:
    python3 demo_goemotions.py

Author: AI Assistant
Date: September 2025
"""

import sys
from pathlib import Path

def demo_basic_usage():
    """Demonstrate basic GoEmotions usage."""
    try:
        from goemotions import GoEmotionsONNX, categorize_funniness
        
        print("🎭 GoEmotions Demo - Basic Usage")
        print("=" * 50)
        
        # Initialize the model
        print("Loading GoEmotions ONNX model...")
        model = GoEmotionsONNX()
        print("✓ Model loaded successfully!")
        
        # Test posts with varying levels of humor
        test_posts = [
            "Why don't scientists trust atoms? Because they make up everything!",
            "I told my wife she was drawing her eyebrows too high. She looked surprised.",
            "Parallel lines have so much in common. It's a shame they'll never meet.",
            "I haven't slept for ten days, because that would be too long.",
            "The weather is nice today.",
            "I'm feeling sad about the situation.",
            "My code finally works! I'm so excited!",
            "Time flies like an arrow. Fruit flies like a banana.",
            "I'm reading a book about anti-gravity. It's impossible to put down!",
            "The meeting was canceled due to scheduling conflicts."
        ]
        
        print(f"\nAnalyzing {len(test_posts)} posts...")
        print("-" * 50)
        
        # Analyze all posts at once (batch processing)
        results = model.funniness_scores(test_posts)
        
        # Display results
        for i, (post, result) in enumerate(zip(test_posts, results), 1):
            score = result['score']
            category = categorize_funniness(score)
            components = result['components']
            
            print(f"\n{i:2d}. [{score:.3f}] {category.upper()}")
            print(f"    Text: {post}")
            print(f"    Components: amusement={components['amusement']:.3f}, "
                  f"joy={components['joy']:.3f}, surprise={components['surprise']:.3f}, "
                  f"excitement={components['excitement']:.3f}")
        
        # Find the funniest posts
        funny_posts = [(post, result) for post, result in zip(test_posts, results) 
                      if result['score'] >= 0.35]
        
        print(f"\n🏆 FUNNIEST POSTS (score ≥ 0.35)")
        print("=" * 50)
        
        if funny_posts:
            # Sort by funniness score
            funny_posts.sort(key=lambda x: x[1]['score'], reverse=True)
            
            for i, (post, result) in enumerate(funny_posts, 1):
                score = result['score']
                print(f"{i}. [{score:.3f}] {post}")
        else:
            print("No posts detected as funny in this batch.")
        
        # Statistics
        scores = [result['score'] for result in results]
        avg_score = sum(scores) / len(scores)
        max_score = max(scores)
        min_score = min(scores)
        
        print(f"\n📊 STATISTICS")
        print("-" * 30)
        print(f"Posts analyzed: {len(test_posts)}")
        print(f"Average funniness: {avg_score:.3f}")
        print(f"Highest score: {max_score:.3f}")
        print(f"Lowest score: {min_score:.3f}")
        print(f"Funny posts: {len([s for s in scores if s >= 0.60])}")
        print(f"Maybe funny: {len([s for s in scores if 0.35 <= s < 0.60])}")
        print(f"Not funny: {len([s for s in scores if s < 0.35])}")
        
        return True
        
    except ImportError as e:
        print(f"❌ Import error: {e}")
        print("Make sure you have installed the required dependencies:")
        print("pip install transformers optimum[onnxruntime] onnx onnxruntime")
        return False
    except FileNotFoundError as e:
        print("❌ ONNX model not found!")
        print("Please run the setup script first:")
        print("python3 setup_goemotions.py")
        return False
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

def demo_single_analysis():
    """Demonstrate single post analysis with detailed emotion breakdown."""
    try:
        from goemotions import GoEmotionsONNX
        
        print("\n🔍 GoEmotions Demo - Detailed Analysis")
        print("=" * 50)
        
        model = GoEmotionsONNX()
        
        # Analyze a specific joke
        joke = "I told my computer I needed a break. Now it won't stop sending me Kit-Kat ads."
        
        print(f"Analyzing: {joke}")
        print("-" * 50)
        
        # Get funniness score
        funniness_result = model.funniness_score(joke)
        print(f"Funniness Score: {funniness_result['score']:.4f}")
        print(f"Humor Components:")
        for emotion, score in funniness_result['components'].items():
            print(f"  {emotion.capitalize()}: {score:.4f}")
        
        # Get full emotion analysis
        all_emotions = model.analyze_emotions(joke)
        
        print(f"\nAll Emotions (top 10):")
        # Sort emotions by score
        sorted_emotions = sorted(all_emotions.items(), key=lambda x: x[1], reverse=True)
        
        for i, (emotion, score) in enumerate(sorted_emotions[:10], 1):
            print(f"  {i:2d}. {emotion.capitalize()}: {score:.4f}")
        
        return True
        
    except Exception as e:
        print(f"❌ Error in detailed analysis: {e}")
        return False

def demo_batch_performance():
    """Demonstrate batch processing performance."""
    try:
        from goemotions import GoEmotionsONNX
        import time
        
        print("\n⚡ GoEmotions Demo - Performance Test")
        print("=" * 50)
        
        model = GoEmotionsONNX()
        
        # Create a larger batch for performance testing
        base_jokes = [
            "Why don't eggs tell jokes? They'd crack each other up!",
            "I'm afraid for the calendar. Its days are numbered.",
            "What do you call a fake noodle? An impasta!",
            "Why don't scientists trust atoms? Because they make up everything!",
            "I only know 25 letters of the alphabet. I don't know Y.",
        ]
        
        # Repeat to create a larger batch
        large_batch = base_jokes * 50  # 250 posts for better performance testing
        
        print(f"Processing {len(large_batch)} posts...")
        
        start_time = time.time()
        results = model.funniness_scores(large_batch)
        end_time = time.time()
        
        processing_time = end_time - start_time
        posts_per_second = len(large_batch) / processing_time
        
        print(f"✓ Processed {len(large_batch)} posts in {processing_time:.2f} seconds")
        print(f"✓ Rate: {posts_per_second:.1f} posts/second")
        print(f"✓ Average time per post: {(processing_time / len(large_batch)) * 1000:.1f} ms")
        
        # Show distribution of scores
        scores = [result['score'] for result in results]
        funny_count = len([s for s in scores if s >= 0.60])
        maybe_count = len([s for s in scores if 0.35 <= s < 0.60])
        not_funny_count = len([s for s in scores if s < 0.35])
        
        print(f"\nScore Distribution:")
        print(f"  Funny (≥0.60): {funny_count} ({funny_count/len(scores)*100:.1f}%)")
        print(f"  Maybe (0.35-0.59): {maybe_count} ({maybe_count/len(scores)*100:.1f}%)")
        print(f"  Not funny (<0.35): {not_funny_count} ({not_funny_count/len(scores)*100:.1f}%)")
        
        return True
        
    except Exception as e:
        print(f"❌ Error in performance test: {e}")
        return False

def main():
    """Run all demos."""
    print("🎭 GoEmotions ONNX Module Demo")
    print("=" * 60)
    
    # Check if model exists
    model_path = Path("goemo-onnx/model.onnx")
    if not model_path.exists():
        print("❌ ONNX model not found!")
        print("Please run the setup first:")
        print("  python3 setup_goemotions.py")
        print("\nOr export manually:")
        print("  optimum-cli export onnx --model SamLowe/roberta-base-go_emotions --task text-classification goemo-onnx/")
        return
    
    success = True
    
    # Run basic demo
    if not demo_basic_usage():
        success = False
    
    # Run detailed analysis demo
    if success and not demo_single_analysis():
        success = False
    
    # Run performance demo
    if success and not demo_batch_performance():
        success = False
    
    if success:
        print("\n🎉 All demos completed successfully!")
        print("\nNext steps:")
        print("  • Try: python3 test_goemotions.py --create-sample")
        print("  • Then: python3 test_goemotions.py sample_posts.csv results.csv")
        print("  • Read: README_GOEMOTIONS.md for detailed documentation")
    else:
        print("\n❌ Some demos failed. Check the error messages above.")

if __name__ == "__main__":
    main()
