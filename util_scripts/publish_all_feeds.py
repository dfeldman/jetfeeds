#!/usr/bin/env python3
"""
Batch publish all feeds to Bluesky
"""
import asyncio
import os
from atproto import Client
from config import Config

# Feed metadata - customize these for your feeds
FEED_METADATA = {
    'positive-vibes': {
        'displayName': 'Positive Vibes',
        'description': 'Posts with positive sentiment and uplifting content'
    },
    'negative-sentiment': {
        'displayName': 'Critical Takes', 
        'description': 'Posts with critical analysis and negative sentiment'
    },
    'neutral-news': {
        'displayName': 'Neutral News',
        'description': 'Factual, neutral news and information'
    },
    'haiku-garden': {
        'displayName': 'Haiku Garden',
        'description': 'Beautiful haiku poetry from the community'
    },
    'short-poetry': {
        'displayName': 'Short Poetry',
        'description': 'Brief poems and poetic expressions'
    },
    'topic-technology': {
        'displayName': 'Tech Talk',
        'description': 'Technology discussions and innovations'
    },
    'topic-science': {
        'displayName': 'Science Hub',
        'description': 'Scientific discoveries and discussions'
    },
    'topic-art & culture': {
        'displayName': 'Arts & Culture',
        'description': 'Art, culture, and creative expressions'
    },
    'news-events': {
        'displayName': 'News & Events',
        'description': 'Current news and important events'
    },
    'physics-papers': {
        'displayName': 'Physics Papers',
        'description': 'Latest physics research and papers'
    },
    'biology-papers': {
        'displayName': 'Biology Papers',
        'description': 'Latest biology and life sciences research'
    },
    'cs-papers': {
        'displayName': 'Computer Science Papers',
        'description': 'Latest computer science research'
    },
    'medicine-papers': {
        'displayName': 'Medical Papers',
        'description': 'Latest medical and health research'
    },
    'chemistry-papers': {
        'displayName': 'Chemistry Papers',
        'description': 'Latest chemistry research and papers'
    },
    'math-papers': {
        'displayName': 'Math Papers',
        'description': 'Latest mathematics research'
    },
    'psychology-papers': {
        'displayName': 'Psychology Papers',
        'description': 'Latest psychology and behavioral research'
    },
    'semantic-technology': {
        'displayName': 'Tech Semantic',
        'description': 'Technology posts found through semantic analysis'
    },
    'semantic-ai-ml': {
        'displayName': 'AI/ML Semantic',
        'description': 'AI and machine learning content via semantic matching'
    },
    'semantic-science': {
        'displayName': 'Science Semantic',
        'description': 'Science content found through semantic analysis'
    },
    'semantic-climate': {
        'displayName': 'Climate Semantic',
        'description': 'Climate and environmental content'
    },
    'semantic-health': {
        'displayName': 'Health Semantic',
        'description': 'Health and wellness content'
    },
    'semantic-space': {
        'displayName': 'Space Semantic',
        'description': 'Space, astronomy, and exploration content'
    },
    'semantic-crypto': {
        'displayName': 'Crypto Semantic',
        'description': 'Cryptocurrency and blockchain content'
    },
    'semantic-gaming': {
        'displayName': 'Gaming Semantic',
        'description': 'Gaming and esports content'
    }
}

async def publish_feeds():
    """Publish all feeds to Bluesky"""
    config = Config()
    
    # Check credentials
    if not config.bluesky_handle or not config.bluesky_password:
        print("Error: Set BLUESKY_HANDLE and BLUESKY_PASSWORD environment variables")
        return
    
    print(f"Publishing feeds for {config.bluesky_handle}")
    print(f"Service DID: {config.api.service_did}")
    print(f"Service URL: https://{config.hostname}")
    print()
    
    # Initialize client
    client = Client()
    
    try:
        # Login
        print("Logging in to Bluesky...")
        client.login(config.bluesky_handle, config.bluesky_password)
        print("✓ Login successful")
        print()
        
        # Publish each feed
        for feed_id, metadata in FEED_METADATA.items():
            try:
                print(f"Publishing feed: {feed_id}")
                
                # Create feed generator record
                record = {
                    'did': config.api.service_did,
                    'displayName': metadata['displayName'],
                    'description': metadata['description'],
                    'createdAt': client.get_current_time_iso()
                }
                
                # Publish the record
                uri = client.com.atproto.repo.putRecord({
                    'repo': client.me.did,
                    'collection': 'app.bsky.feed.generator',
                    'rkey': feed_id,
                    'record': record
                })
                
                print(f"  ✓ Published: {uri.uri}")
                
            except Exception as e:
                print(f"  ✗ Error publishing {feed_id}: {e}")
        
        print()
        print("✓ Feed publishing completed!")
        print()
        print("Your feeds should now be discoverable in Bluesky!")
        print("Users can find them by searching for your handle or feed names.")
        
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(publish_feeds())
