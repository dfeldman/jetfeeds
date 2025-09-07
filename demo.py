#!/usr/bin/env python3
"""
Demo script showing the Bluesky Feed Generator capabilities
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
                'text': 'Excited about the latest developments in machine learning and AI! The new transformer models are incredible.',
                'createdAt': '2024-01-01T12:10:00Z', 
                'uri': 'at://demo.com/post/3'
            },
            'cid': 'demo_cid_3'
        }
    },
    {
        'did': 'did:plc:demo4',
        'commit': {
            'record': {
                'text': 'This is the worst day ever. Nothing is going right and I hate everything.',
                'createdAt': '2024-01-01T12:15:00Z',
                'uri': 'at://demo.com/post/4'
            },
            'cid': 'demo_cid_4'
        }
    },
    {
        'did': 'did:plc:demo5',
        'commit': {
            'record': {
                'text': 'According to recent research, climate change impacts are accelerating faster than previously predicted.',
                'createdAt': '2024-01-01T12:20:00Z',
                'uri': 'at://demo.com/post/5'
            },
            'cid': 'demo_cid_5'
        }
    }
]

async def run_demo():
    """Run the feed generator demo"""
    print("🚀 Bluesky Feed Generator Demo")
    print("=" * 50)
    
    # Import components
    from config import Config
    from nlp_processor import NLPProcessor
    from feed_generators import (
        PositiveSentimentFeed, NegativeSentimentFeed,
        HaikuFeed, TechnologyFeed
    )
    
    # Initialize components
    config = Config()
    nlp = NLPProcessor(config.nlp)
    
    # Initialize feeds
    feeds = [
        PositiveSentimentFeed(),
        NegativeSentimentFeed(), 
        HaikuFeed(),
        TechnologyFeed()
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
        
        # Analyze with NLP
        nlp_result = await nlp.analyze(text)
        
        # Show NLP results
        print(f"   🧠 NLP Analysis:")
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
    
    print(f"\n✨ Demo complete! The feed generator successfully:")
    print(f"   - Analyzed {len(DEMO_POSTS)} posts with NLP")
    print(f"   - Applied sentiment analysis and topic detection")
    print(f"   - Sorted posts into {len(feeds)} specialized feeds")
    print(f"   - Demonstrated haiku detection and scoring")

async def run_api_demo():
    """Demo the API server with mock data"""
    print("\n🌐 API Server Demo")
    print("=" * 30)
    
    from database_feed_api import create_database_feed_api
    from feed_engine import FeedEngine
    
    try:
        # Create test server with database API
        feed_engine = FeedEngine()
        api = create_database_feed_api(feed_engine)
        
        print("✅ Mock API server created")
        print("📡 Available endpoints:")
        print("   - GET /feeds - List all feeds")
        print("   - GET /feeds/{feed_id} - Get specific feed")
        print("   - GET /health - Health check")
        print("   - GET /metrics - Processing metrics")
        
        # You can start the server with:
        # await api.start_server()
        
    except Exception as e:
        print(f"❌ Error creating API server: {e}")

if __name__ == "__main__":
    async def main():
        await run_demo()
        await run_api_demo()
        
        print(f"\n🎯 Next Steps:")
        print(f"   1. Run the full application: python main.py")
        print(f"   2. Test individual components: python main.py test-nlp")
        print(f"   3. Use the CLI tool: python cli.py --help")
        print(f"   4. Deploy with Docker: docker-compose up")
    
    asyncio.run(main())
