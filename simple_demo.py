#!/usr/bin/env python3
"""
Simple demo script to test basic functionality without heavy NLP models
"""
import asyncio
import json
from datetime import datetime

# Mock data for demonstration
DEMO_POSTS = [
    {
        'did': 'did:plc:demo1',
        'commit': {
            'record': {
                'text': 'I absolutely love this beautiful sunny day! Everything is amazing! 🌞',
                'createdAt': '2024-01-01T12:00:00Z',
                'uri': 'at://demo.com/post/1'
            },
            'cid': 'demo_cid_1'
        }
    },
    {
        'did': 'did:plc:demo2', 
        'commit': {
            'record': {
                'text': 'Old silent pond\nA frog jumps into\nThe sound of water',
                'createdAt': '2024-01-01T12:05:00Z',
                'uri': 'at://demo.com/post/2'
            },
            'cid': 'demo_cid_2'
        }
    },
    {
        'did': 'did:plc:demo3',
        'commit': {
            'record': {
                'text': 'Programming in Python is awesome! I love AI and machine learning.',
                'createdAt': '2024-01-01T12:10:00Z', 
                'uri': 'at://demo.com/post/3'
            },
            'cid': 'demo_cid_3'
        }
    }
]

class MockNLPResult:
    """Mock NLP result for testing"""
    def __init__(self, text):
        self.sentiment = None
        self.is_haiku = False
        self.haiku_lines = None
        self.topics = []
        
        # Simple rule-based analysis for demo
        text_lower = text.lower()
        
        # Basic sentiment
        positive_words = ['love', 'amazing', 'awesome', 'beautiful', 'great']
        negative_words = ['hate', 'terrible', 'awful', 'bad']
        
        pos_count = sum(1 for word in positive_words if word in text_lower)
        neg_count = sum(1 for word in negative_words if word in text_lower)
        
        if pos_count > neg_count:
            score = 0.8
        elif neg_count > pos_count:
            score = -0.8
        else:
            score = 0.0
            
        self.sentiment = {'combined_score': score}
        
        # Basic haiku detection (3 lines)
        if '\n' in text and len(text.split('\n')) == 3:
            self.is_haiku = True
            self.haiku_lines = text.split('\n')
        
        # Basic topic detection
        if any(word in text_lower for word in ['python', 'programming', 'ai', 'machine learning']):
            self.topics.append('technology')

async def run_simple_demo():
    """Run a simplified demo without heavy dependencies"""
    print("🚀 Bluesky Feed Generator - Simple Demo")
    print("=" * 50)
    
    # Import only the base components we need
    try:
        from feed_generators.sentiment_feed import PositiveSentimentFeed
        from feed_generators.haiku_feed import HaikuFeed
        print("✅ Successfully imported feed generators")
    except ImportError as e:
        print(f"❌ Import error: {e}")
        return
    
    # Initialize feeds
    feeds = [
        PositiveSentimentFeed(),
        HaikuFeed()
    ]
    
    print(f"📊 Initialized {len(feeds)} feed generators:")
    for feed in feeds:
        print(f"  - {feed.name} ({feed.feed_id})")
    print()
    
    # Process demo posts
    print("📝 Processing demo posts...")
    print()
    
    for i, post in enumerate(DEMO_POSTS, 1):
        text = post['commit']['record']['text']
        print(f"{i}. Processing: \"{text[:60]}...\"")
        
        # Create mock NLP result
        nlp_result = MockNLPResult(text)
        
        # Show analysis results
        print(f"   🧠 Analysis:")
        if nlp_result.sentiment:
            sentiment_score = nlp_result.sentiment.get('combined_score', 0)
            sentiment_label = "Positive" if sentiment_score > 0.1 else "Negative" if sentiment_score < -0.1 else "Neutral"
            print(f"      Sentiment: {sentiment_label} ({sentiment_score:.2f})")
        
        print(f"      Is Haiku: {nlp_result.is_haiku}")
        
        # Add to feeds
        print(f"   📂 Adding to feeds:")
        for feed in feeds:
            try:
                initial_count = len(feed.posts)
                await feed.add_post(post, nlp_result)
                if len(feed.posts) > initial_count:
                    score = await feed.calculate_score(post, nlp_result)
                    print(f"      ✅ {feed.name} (score: {score:.2f})")
                else:
                    print(f"      ❌ {feed.name} (rejected)")
            except Exception as e:
                print(f"      ⚠️  {feed.name} (error: {e})")
        
        print()
    
    # Show final feed results
    print("📋 Final Feed Results:")
    print("=" * 50)
    
    for feed in feeds:
        print(f"\n🔸 {feed.name}")
        print(f"   Description: {feed.description}")
        print(f"   Posts: {len(feed.posts)}")
        
        if feed.posts:
            print(f"   Top posts:")
            for j, post in enumerate(feed.get_feed(3), 1):
                print(f"     {j}. \"{post.text[:50]}...\" (score: {post.score:.2f})")
        else:
            print(f"   No posts matched this feed's criteria")
    
    print(f"\n✨ Simple demo complete!")
    print(f"   - Processed {len(DEMO_POSTS)} posts")
    print(f"   - Applied basic sentiment and haiku analysis")
    print(f"   - Sorted posts into {len(feeds)} feeds")

def test_basic_imports():
    """Test if we can import core modules"""
    print("🔍 Testing basic imports...")
    
    try:
        from config import Config
        print("✅ Config imported successfully")
    except ImportError as e:
        print(f"❌ Config import failed: {e}")
    
    try:
        from feed_generators.base import BaseFeedGenerator
        print("✅ BaseFeedGenerator imported successfully")
    except ImportError as e:
        print(f"❌ BaseFeedGenerator import failed: {e}")
    
    try:
        from feed_generators.sentiment_feed import PositiveSentimentFeed
        print("✅ PositiveSentimentFeed imported successfully")
    except ImportError as e:
        print(f"❌ PositiveSentimentFeed import failed: {e}")
    
    try:
        from jetstream_client import JetStreamClient
        print("✅ JetStreamClient imported successfully")
    except ImportError as e:
        print(f"❌ JetStreamClient import failed: {e}")

if __name__ == "__main__":
    print("🧪 Running basic functionality tests\n")
    
    # Test imports first
    test_basic_imports()
    print()
    
    # Run simple demo
    asyncio.run(run_simple_demo())
