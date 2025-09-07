#!/usr/bin/env python3
"""
Process all 10k BlueSky posts with improved humor detection 
and generate an output file with the funniest posts.
"""

import csv
import base64
import time
import json
from datetime import datetime
from goemotions import GoEmotionsONNX

def process_all_10k_posts():
    """Process all 10k posts and find the funniest ones."""
    
    print("PROCESSING ALL 10K BLUESKY POSTS WITH IMPROVED HUMOR DETECTION")
    print("=" * 70)
    
    # Load all posts
    posts = []
    post_metadata = []  # Store any metadata we might want to keep
    
    print("Loading posts from bluesky_10k_posts.csv...")
    
    try:
        with open('bluesky_10k_posts.csv', 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            
            for i, row in enumerate(reader):
                if i % 1000 == 0:
                    print(f"Loaded {i} posts...")
                
                try:
                    encoded_text = row.get('encoded_post', '')
                    if encoded_text:
                        decoded_text = base64.b64decode(encoded_text.encode('utf-8')).decode('utf-8')
                        posts.append(decoded_text)
                        post_metadata.append({
                            'row_number': i + 1,
                            'character_length': len(decoded_text),
                            'word_count': len(decoded_text.split())
                        })
                
                except Exception as e:
                    print(f"Error processing row {i}: {e}")
                    continue
        
        print(f"Successfully loaded {len(posts)} posts")
        
    except FileNotFoundError:
        print("ERROR: bluesky_10k_posts.csv not found!")
        return
    except Exception as e:
        print(f"ERROR loading dataset: {e}")
        return
    
    if not posts:
        print("No posts loaded - exiting")
        return
    
    # Process with improved humor detection
    print(f"\nProcessing {len(posts)} posts with improved humor detection...")
    print("This may take several minutes...")
    
    model = GoEmotionsONNX(
        use_improved_humor=True, 
        enable_token_truncation=True, 
        max_tokens=128
    )
    
    # Process in batches for better memory management and progress tracking
    batch_size = 100
    all_results = []
    total_processing_time = 0
    
    for i in range(0, len(posts), batch_size):
        batch_start = i
        batch_end = min(i + batch_size, len(posts))
        batch_posts = posts[batch_start:batch_end]
        
        print(f"Processing batch {i//batch_size + 1}/{(len(posts) + batch_size - 1)//batch_size} "
              f"(posts {batch_start+1}-{batch_end})...")
        
        batch_start_time = time.time()
        batch_results = model.funniness_scores(batch_posts)
        batch_time = time.time() - batch_start_time
        total_processing_time += batch_time
        
        all_results.extend(batch_results)
        
        batch_speed = len(batch_posts) / batch_time
        print(f"  Batch completed in {batch_time:.2f}s ({batch_speed:.1f} posts/sec)")
    
    print(f"\nTotal processing time: {total_processing_time:.2f}s")
    print(f"Average speed: {len(posts)/total_processing_time:.1f} posts/sec")
    
    # Combine posts, metadata, and results
    combined_data = []
    for i, (post, metadata, result) in enumerate(zip(posts, post_metadata, all_results)):
        combined_data.append({
            'original_row': metadata['row_number'],
            'post_text': post,
            'character_length': metadata['character_length'],
            'word_count': metadata['word_count'],
            'humor_score': result['score'],
            'original_score': result.get('original_score', 0),
            'feature_score': result.get('feature_score', 0),
            'humor_components': result['components'],
            'detected_features': result.get('improved_features', {}),
            'processing_order': i + 1
        })
    
    # Sort by humor score
    combined_data.sort(key=lambda x: x['humor_score'], reverse=True)
    
    # Generate output files
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # 1. Top 100 funniest posts (detailed)
    top_100_filename = f"funniest_posts_top100_{timestamp}.csv"
    generate_top_100_csv(combined_data[:100], top_100_filename)
    
    # 2. Top 1000 funniest posts (summary)
    top_1000_filename = f"funniest_posts_top1000_{timestamp}.csv"
    generate_top_1000_csv(combined_data[:1000], top_1000_filename)
    
    # 3. Analysis summary
    analysis_filename = f"humor_analysis_summary_{timestamp}.txt"
    generate_analysis_summary(combined_data, analysis_filename, total_processing_time)
    
    # 4. Full results (for further analysis)
    full_results_filename = f"all_posts_humor_scores_{timestamp}.csv"
    generate_full_results_csv(combined_data, full_results_filename)
    
    print(f"\n" + "=" * 70)
    print("OUTPUT FILES GENERATED:")
    print("=" * 70)
    print(f"📄 {top_100_filename} - Top 100 funniest posts (detailed)")
    print(f"📄 {top_1000_filename} - Top 1000 funniest posts (summary)")
    print(f"📄 {analysis_filename} - Analysis summary and statistics")
    print(f"📄 {full_results_filename} - All posts with humor scores")
    
    # Show preview of top results
    print(f"\n" + "=" * 70)
    print("PREVIEW: TOP 10 FUNNIEST POSTS")
    print("=" * 70)
    
    for i, item in enumerate(combined_data[:10]):
        print(f"\n#{i+1} - Humor Score: {item['humor_score']:.3f}")
        print(f"Original Score: {item['original_score']:.3f}")
        
        # Show features
        features = []
        for feature, value in item['detected_features'].items():
            if value > 0:
                if feature == 'explicit_humor_penalty':
                    features.append(f"PENALTY:{value:.2f}")
                else:
                    features.append(f"{feature[:8]}:{value:.2f}")
        
        if features:
            print(f"Features: {', '.join(features)}")
        
        # Clean and preview text
        text_preview = item['post_text'].replace('\n', ' ').replace('\r', ' ')
        if len(text_preview) > 100:
            text_preview = text_preview[:100] + "..."
        print(f"Text: {text_preview}")

def generate_top_100_csv(top_data, filename):
    """Generate detailed CSV for top 100 posts."""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        # Headers
        writer.writerow([
            'rank', 'humor_score', 'original_score', 'boost_factor', 
            'character_length', 'word_count', 'detected_features',
            'amusement', 'joy', 'surprise', 'excitement', 'realization',
            'post_text'
        ])
        
        for i, item in enumerate(top_data):
            boost_factor = (item['humor_score'] / item['original_score']) if item['original_score'] > 0 else 0
            
            # Format detected features
            features_str = json.dumps(item['detected_features'])
            
            writer.writerow([
                i + 1,
                f"{item['humor_score']:.4f}",
                f"{item['original_score']:.4f}",
                f"{boost_factor:.2f}",
                item['character_length'],
                item['word_count'],
                features_str,
                f"{item['humor_components'].get('amusement', 0):.4f}",
                f"{item['humor_components'].get('joy', 0):.4f}",
                f"{item['humor_components'].get('surprise', 0):.4f}",
                f"{item['humor_components'].get('excitement', 0):.4f}",
                f"{item['humor_components'].get('realization', 0):.4f}",
                item['post_text']
            ])

def generate_top_1000_csv(top_data, filename):
    """Generate summary CSV for top 1000 posts."""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        writer.writerow(['rank', 'humor_score', 'original_score', 'post_text'])
        
        for i, item in enumerate(top_data):
            writer.writerow([
                i + 1,
                f"{item['humor_score']:.4f}",
                f"{item['original_score']:.4f}",
                item['post_text']
            ])

def generate_full_results_csv(all_data, filename):
    """Generate CSV with all posts and their scores."""
    with open(filename, 'w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        
        writer.writerow([
            'original_row', 'humor_score', 'original_score', 'feature_score',
            'character_length', 'word_count', 'post_text'
        ])
        
        for item in all_data:
            writer.writerow([
                item['original_row'],
                f"{item['humor_score']:.4f}",
                f"{item['original_score']:.4f}",
                f"{item['feature_score']:.4f}",
                item['character_length'],
                item['word_count'],
                item['post_text']
            ])

def generate_analysis_summary(all_data, filename, processing_time):
    """Generate analysis summary text file."""
    with open(filename, 'w', encoding='utf-8') as f:
        f.write("BLUESKY 10K POSTS HUMOR ANALYSIS SUMMARY\n")
        f.write("=" * 50 + "\n")
        f.write(f"Analysis Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Total Posts Processed: {len(all_data):,}\n")
        f.write(f"Processing Time: {processing_time:.2f} seconds\n")
        f.write(f"Average Speed: {len(all_data)/processing_time:.1f} posts/sec\n\n")
        
        # Score statistics
        scores = [item['humor_score'] for item in all_data]
        original_scores = [item['original_score'] for item in all_data]
        
        f.write("HUMOR SCORE STATISTICS:\n")
        f.write("-" * 30 + "\n")
        f.write(f"Improved Scores - Min: {min(scores):.4f}, Max: {max(scores):.4f}, Avg: {sum(scores)/len(scores):.4f}\n")
        f.write(f"Original Scores - Min: {min(original_scores):.4f}, Max: {max(original_scores):.4f}, Avg: {sum(original_scores)/len(original_scores):.4f}\n\n")
        
        # Threshold counts
        thresholds = [0.05, 0.10, 0.15, 0.20, 0.25]
        f.write("POSTS ABOVE HUMOR THRESHOLDS:\n")
        f.write("-" * 35 + "\n")
        
        for threshold in thresholds:
            improved_count = sum(1 for score in scores if score >= threshold)
            original_count = sum(1 for score in original_scores if score >= threshold)
            f.write(f"Above {threshold:.2f}: {original_count:,} → {improved_count:,} ({improved_count/original_count:.1f}x)\n")
        
        f.write("\n")
        
        # Feature usage statistics
        f.write("FEATURE DETECTION STATISTICS:\n")
        f.write("-" * 35 + "\n")
        
        feature_counts = {}
        penalty_count = 0
        
        for item in all_data:
            for feature, value in item['detected_features'].items():
                if value > 0:
                    if feature == 'explicit_humor_penalty':
                        penalty_count += 1
                    else:
                        feature_counts[feature] = feature_counts.get(feature, 0) + 1
        
        f.write(f"Posts with explicit humor penalty: {penalty_count:,} ({penalty_count/len(all_data)*100:.1f}%)\n")
        for feature, count in sorted(feature_counts.items(), key=lambda x: x[1], reverse=True):
            f.write(f"Posts with {feature}: {count:,} ({count/len(all_data)*100:.1f}%)\n")

if __name__ == "__main__":
    process_all_10k_posts()
