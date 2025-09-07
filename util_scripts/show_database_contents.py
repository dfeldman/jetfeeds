#!/usr/bin/env python3
"""
Show current database contents without deleting anything.
Useful for checking what would be deleted before running the cleanup script.
"""
import sys
import os

# Add the parent directory to the path to import modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import Post, FeedPost, SubscriptionState, UserCursor, db
import peewee
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def show_database_contents():
    """Show current database contents without making any changes"""
    
    try:
        # Connect to database if not already connected
        if db.is_closed():
            db.connect()
            logger.info("Connected to database")
        
        print("📊 Current Database Contents")
        print("=" * 40)
        
        # Get counts
        post_count = Post.select().count()
        feedpost_count = FeedPost.select().count()
        subscription_count = SubscriptionState.select().count()
        cursor_count = UserCursor.select().count()
        total_records = post_count + feedpost_count + subscription_count + cursor_count
        
        print(f"Posts: {post_count:,}")
        print(f"Feed-Post relationships: {feedpost_count:,}")
        print(f"Subscription states: {subscription_count:,}")
        print(f"User cursors: {cursor_count:,}")
        print("-" * 40)
        print(f"Total records: {total_records:,}")
        
        if total_records == 0:
            print("\n✅ Database is empty")
        else:
            print(f"\n💾 Database contains {total_records:,} records")
            print("Run 'python3 clean_database.py' to clean it out")
        
        # Show some sample data if available
        if post_count > 0:
            print(f"\n📝 Sample Posts (showing 3 of {post_count:,}):")
            for i, post in enumerate(Post.select().limit(3)):
                print(f"  {i+1}. {post.text[:60]}{'...' if len(post.text) > 60 else ''}")
                print(f"     URI: {post.uri}")
                print(f"     Created: {post.created_at}")
        
        # Show feed distribution
        if feedpost_count > 0:
            print(f"\n📊 Feed Distribution (showing top 5 feeds by post count):")
            feed_counts = (FeedPost
                          .select(FeedPost.feed_id, peewee.fn.COUNT(FeedPost.id).alias('count'))
                          .group_by(FeedPost.feed_id)
                          .order_by(peewee.fn.COUNT(FeedPost.id).desc())
                          .limit(5))
            
            for feed in feed_counts:
                print(f"  {feed.feed_id}: {feed.count:,} posts")
        
    except Exception as e:
        logger.error(f"Error querying database: {e}")
        sys.exit(1)
    
    finally:
        # Close database connection
        if not db.is_closed():
            db.close()

if __name__ == "__main__":
    try:
        show_database_contents()
        
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)
