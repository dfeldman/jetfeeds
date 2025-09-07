#!/usr/bin/env python3
"""
Analyze the current humor detection results and develop improved humor scoring.
"""

import csv
import base64
import re
from collections import Counter
from typing import List, Dict, Tuple
import statistics

def load_humor_results() -> List[Dict]:
    """Load the humor analysis results from CSV."""
    results = []
    
    with open('test_posts_results.csv', 'r', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                # Decode the post text
                encoded_text = row.get('text_b64', '')
                decoded_text = base64.b64decode(encoded_text.encode('utf-8')).decode('utf-8')
                
                result = {
                    'text': decoded_text,
                    'funniness_score': float(row.get('funniness_score', 0)),
                    'amusement': float(row.get('amusement', 0)),
                    'joy': float(row.get('joy', 0)),
                    'surprise': float(row.get('surprise', 0)),
                    'excitement': float(row.get('excitement', 0)),
                    'realization': float(row.get('realization', 0))
                }
                results.append(result)
            except Exception as e:
                print(f"Error processing row: {e}")
                continue
    
    return results

def analyze_humor_patterns(results: List[Dict]) -> None:
    """Analyze what patterns make posts score high on humor."""
    
    print("HUMOR DETECTION ANALYSIS")
    print("=" * 60)
    
    # Sort by funniness score
    sorted_results = sorted(results, key=lambda x: x['funniness_score'], reverse=True)
    
    print(f"\nAnalyzed {len(results)} posts")
    print(f"Score range: {min(r['funniness_score'] for r in results):.3f} - {max(r['funniness_score'] for r in results):.3f}")
    print(f"Average score: {statistics.mean(r['funniness_score'] for r in results):.3f}")
    
    # Analyze top 50 "funny" posts
    top_funny = sorted_results[:50]
    
    print(f"\nTOP 50 'FUNNY' POSTS ANALYSIS:")
    print("-" * 40)
    
    # Look for explicit humor words
    explicit_humor_words = [
        'lol', 'haha', 'funny', 'laugh', 'laughing', 'hilarious', 'joke', 'humor',
        'comedy', 'comic', 'amusing', 'witty', 'silly', 'ridiculous', 'absurd',
        'rofl', 'lmao', 'lmfao', '😂', '🤣', '😄', '😆'
    ]
    
    explicit_humor_count = 0
    explicit_humor_examples = []
    
    for post in top_funny:
        text_lower = post['text'].lower()
        contains_explicit = any(word in text_lower for word in explicit_humor_words)
        if contains_explicit:
            explicit_humor_count += 1
            if len(explicit_humor_examples) < 5:
                found_words = [word for word in explicit_humor_words if word in text_lower]
                explicit_humor_examples.append((post['text'][:100], found_words, post['funniness_score']))
    
    print(f"Posts with explicit humor words: {explicit_humor_count}/50 ({explicit_humor_count/50*100:.1f}%)")
    
    print(f"\nExamples of explicit humor detection:")
    for text, words, score in explicit_humor_examples:
        print(f"Score {score:.3f}: {words} -> '{text}...'")
    
    # Look for potential actual humor patterns
    print(f"\nLOOKING FOR ACTUAL HUMOR PATTERNS:")
    print("-" * 40)
    
    # Posts without explicit humor words but high scores
    implicit_humor = [post for post in top_funny 
                     if not any(word in post['text'].lower() for word in explicit_humor_words)]
    
    print(f"High-scoring posts WITHOUT explicit humor words: {len(implicit_humor)}")
    
    if implicit_humor:
        print(f"\nTop implicit humor examples:")
        for i, post in enumerate(implicit_humor[:10]):
            print(f"{i+1}. Score {post['funniness_score']:.3f}: '{post['text'][:120]}...'")
    
    # Analyze bottom posts for comparison
    bottom_posts = sorted_results[-50:]
    avg_top = statistics.mean(p['funniness_score'] for p in top_funny)
    avg_bottom = statistics.mean(p['funniness_score'] for p in bottom_posts)
    
    print(f"\nSCORE COMPARISON:")
    print(f"Top 50 average: {avg_top:.3f}")
    print(f"Bottom 50 average: {avg_bottom:.3f}")
    print(f"Difference: {avg_top - avg_bottom:.3f}")

def detect_humor_features(text: str) -> Dict[str, float]:
    """Detect various humor features in text."""
    features = {}
    
    # Incongruity detection (very basic)
    # Look for unexpected word combinations
    incongruity_patterns = [
        r'\b(cat|dog|animal)\b.*\b(programming|coding|computer)\b',
        r'\b(food|eating)\b.*\b(emotion|feeling|sad|happy)\b',
        r'\b(serious|professional)\b.*\b(underwear|pants|clothes)\b',
        r'\b(tiny|huge|enormous)\b.*\b(problem|issue)\b'
    ]
    
    features['incongruity'] = sum(1 for pattern in incongruity_patterns 
                                 if re.search(pattern, text.lower())) / len(incongruity_patterns)
    
    # Wordplay detection (very basic)
    # Look for alliteration, rhymes, puns
    words = text.lower().split()
    
    # Alliteration
    alliteration_count = 0
    for i in range(len(words) - 1):
        if len(words[i]) > 0 and len(words[i+1]) > 0:
            if words[i][0] == words[i+1][0]:
                alliteration_count += 1
    
    features['alliteration'] = min(alliteration_count / max(len(words) - 1, 1), 1.0)
    
    # Question-answer structure (setup/punchline)
    has_question = '?' in text
    has_answer = any(word in text.lower() for word in ['because', 'since', 'so', 'but', 'however'])
    features['qa_structure'] = 1.0 if has_question and has_answer else 0.0
    
    # Exaggeration (use of superlatives and intensifiers)
    exaggeration_words = ['extremely', 'incredibly', 'totally', 'completely', 'absolutely', 
                         'literally', 'definitely', 'obviously', 'clearly', 'really', 'very']
    exaggeration_count = sum(1 for word in exaggeration_words if word in text.lower())
    features['exaggeration'] = min(exaggeration_count / len(text.split()), 1.0)
    
    # Contrast/contradiction
    contrast_pairs = [
        ('but', 'however'), ('although', 'though'), ('while', 'whereas'),
        ('small', 'big'), ('tiny', 'huge'), ('love', 'hate')
    ]
    
    contrast_score = 0
    for pair in contrast_pairs:
        if any(word in text.lower() for word in pair):
            contrast_score += 0.2
    
    features['contrast'] = min(contrast_score, 1.0)
    
    return features

def propose_improved_scoring() -> None:
    """Propose an improved humor scoring system."""
    
    print(f"\nIMPROVED HUMOR SCORING PROPOSAL:")
    print("=" * 60)
    
    print("""
1. REDUCE weight of explicit humor indicators
   - Currently: Posts with 'LOL', 'funny', 'haha' get high scores
   - Proposed: Penalize or ignore explicit humor words
   
2. ADD incongruity detection
   - Look for unexpected word combinations
   - Detect contradiction and contrast
   - Find absurd juxtapositions
   
3. ADD wordplay detection
   - Alliteration, rhyming, puns
   - Word substitution patterns
   - Double meanings
   
4. ADD structural humor
   - Setup/punchline structure
   - Question/answer format
   - Unexpected endings
   
5. ADD contextual awareness
   - Irony and sarcasm detection
   - Reference humor (callbacks, memes)
   - Observational humor patterns
   
6. WEIGHT ADJUSTMENT
   Current: amusement(0.4) + joy(0.25) + surprise(0.2) + excitement(0.1) + realization(0.05)
   Proposed: Add feature-based multipliers and explicit humor penalty
   """)

def main():
    """Main analysis function."""
    results = load_humor_results()
    analyze_humor_patterns(results)
    
    # Test the new feature detection on a few examples
    print(f"\nTESTING NEW FEATURE DETECTION:")
    print("-" * 40)
    
    test_texts = [
        "Why don't scientists trust atoms? Because they make up everything!",
        "I told my wife she was drawing her eyebrows too high. She looked surprised.",
        "LOL that's so funny haha",
        "My code is like my love life - full of bugs and nobody wants to debug it",
        "The weather is nice today"
    ]
    
    for text in test_texts:
        features = detect_humor_features(text)
        print(f"\n'{text}'")
        for feature, score in features.items():
            if score > 0:
                print(f"  {feature}: {score:.3f}")
    
    propose_improved_scoring()

if __name__ == "__main__":
    main()
