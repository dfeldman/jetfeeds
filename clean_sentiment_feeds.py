#!/usr/bin/env python3
"""
Clean up sentiment feeds by removing posts that were incorrectly classified 
due to the transformer label bug (LABEL_1 treated as positive instead of neutral)
"""

import sys
import os
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import db, Post, FeedPost
from nlp_processor import get_nlp_processor
from config import Config
import asyncio
from datetime import datetime

async def clean_sentiment_feeds():
    """
    Re-analyze posts in sentiment feeds and remove those that no longer qualify
    """
    print("Cleaning Sentiment Feeds - Removing Incorrectly Classified Posts")
    print("=" * 70)
    
    config = Config()
    nlp = get_nlp_processor(config)
    
    sentiment_feeds = ['positive-vibes', 'negative-sentiment', 'neutral-news']
    
    for feed_id in sentiment_feeds:
        print(f"\n🔍 Checking feed: {feed_id}")
        
        # Get all posts in this sentiment feed
        posts_query = (Post
                      .select(Post, FeedPost)
                      .join(FeedPost)
                      .where(FeedPost.feed_id == feed_id))
        
        total_posts = posts_query.count()
        print(f"   Total posts in feed: {total_posts}")
        
        posts_to_remove = []
        
        for i, post in enumerate(posts_query, 1):
            if i % 10 == 0:
                print(f"   Processed {i}/{total_posts} posts...")
            
            # Re-analyze the post
            try:
                new_result = await nlp.analyze(post.text)
                
                # Check if post should still be in this feed based on current logic
                should_include = False
                
                if feed_id == 'positive-vibes':
                    # Positive feed: combined_score >= 0.6
                    if hasattr(new_result, 'sentiment') and new_result.sentiment:
                        score = new_result.sentiment.get('combined_score', 0)
                        should_include = score >= 0.6
                
                elif feed_id == 'negative-sentiment':
                    # Negative feed: combined_score <= -0.6
                    if hasattr(new_result, 'sentiment') and new_result.sentiment:
                        score = new_result.sentiment.get('combined_score', 0)
                        should_include = score <= -0.6
                
                elif feed_id == 'neutral-news':
                    # Neutral feed: abs(combined_score) <= 0.3
                    if hasattr(new_result, 'sentiment') and new_result.sentiment:
                        score = new_result.sentiment.get('combined_score', 0)
                        should_include = abs(score) <= 0.3
                
                # If post should not be included, mark for removal
                if not should_include:
                    # Get the original stored sentiment score for comparison
                    metadata = post.metadata or {}
                    nlp_data = metadata.get('nlp', {})
                    old_sentiment = None
                    if isinstance(nlp_data, dict):
                        old_sentiment = nlp_data.get('sentiment', {})
                    
                    old_score = old_sentiment.get('combined_score', 'unknown') if old_sentiment else 'no sentiment'
                    new_score = new_result.sentiment.get('combined_score', 0) if new_result.sentiment else 0
                    
                    posts_to_remove.append({
                        'post': post,
                        'old_score': old_score,
                        'new_score': new_score,
                        'text_preview': post.text[:100] + '...' if len(post.text) > 100 else post.text
                    })
            
            except Exception as e:
                print(f"   Error analyzing post {post.uri}: {e}")
        
        # Show what will be removed
        print(f"\n   Found {len(posts_to_remove)} posts to remove from {feed_id}")
        
        if posts_to_remove:
            print(f"\n   Posts to remove (showing first 5):")
            for item in posts_to_remove[:5]:
                print(f"     - Old score: {item['old_score']}, New score: {item['new_score']:.3f}")
                print(f"       Text: {item['text_preview']}")
            
            # Ask for confirmation
            response = input(f"\n   Remove {len(posts_to_remove)} posts from {feed_id}? (y/N): ")
            
            if response.lower() == 'y':
                # Remove posts from feed
                removed_count = 0
                for item in posts_to_remove:
                    try:
                        # Delete the FeedPost relationship
                        FeedPost.delete().where(
                            (FeedPost.post == item['post']) & 
                            (FeedPost.feed_id == feed_id)
                        ).execute()
                        removed_count += 1
                    except Exception as e:
                        print(f"     Error removing post: {e}")
                
                print(f"   ✅ Removed {removed_count} posts from {feed_id}")
            else:
                print(f"   ⏭️  Skipped {feed_id}")
        else:
            print(f"   ✅ No posts need to be removed from {feed_id}")

async def main():
    """Main function"""
    try:
        await clean_sentiment_feeds()
        print(f"\n🎉 Sentiment feed cleanup complete!")
        print(f"You can now run 'python3 check_positive_feed.py' to verify the cleanup.")
    except KeyboardInterrupt:
        print(f"\n⏹️  Cleanup interrupted by user")
    except Exception as e:
        print(f"\n❌ Error during cleanup: {e}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    asyncio.run(main())
