#!/usr/bin/env python3
"""
Clean out all database contents while preserving the schema.
This script will delete all data from the database tables but keep the table structure intact.
Includes: Posts, Feed-Post relationships, Subscription states, User cursors, and Profile cache.
"""
import sys
import os

# Add the parent directory to the path to import modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import Post, FeedPost, SubscriptionState, UserCursor, ProfileCache, db
import logging

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def clean_database():
    """Clean all data from database tables while preserving schema"""
    
    try:
        # Connect to database if not already connected
        if db.is_closed():
            db.connect()
            logger.info("Connected to database")
        
        logger.info("Starting database cleanup...")
        
        # Get counts before deletion for reporting
        post_count = Post.select().count()
        feedpost_count = FeedPost.select().count()
        subscription_count = SubscriptionState.select().count()
        cursor_count = UserCursor.select().count()
        profile_cache_count = ProfileCache.select().count()
        
        logger.info(f"Current database contents:")
        logger.info(f"  - Posts: {post_count:,}")
        logger.info(f"  - Feed-Post relationships: {feedpost_count:,}")
        logger.info(f"  - Subscription states: {subscription_count:,}")
        logger.info(f"  - User cursors: {cursor_count:,}")
        logger.info(f"  - Profile cache entries: {profile_cache_count:,}")
        
        if post_count == 0 and feedpost_count == 0 and subscription_count == 0 and cursor_count == 0 and profile_cache_count == 0:
            logger.info("Database is already empty. Nothing to clean.")
            return
        
        # Confirm deletion
        print(f"\nThis will permanently delete all {post_count + feedpost_count + subscription_count + cursor_count + profile_cache_count:,} records from the database.")
        print("The database schema (table structure) will be preserved.")
        
        confirm = input("Are you sure you want to proceed? (yes/no): ").strip().lower()
        if confirm not in ['yes', 'y']:
            logger.info("Operation cancelled by user")
            return
        
        # Delete data in order to respect foreign key constraints
        # Delete FeedPost first (references Post)
        logger.info("Deleting feed-post relationships...")
        deleted_feedposts = FeedPost.delete().execute()
        logger.info(f"Deleted {deleted_feedposts:,} feed-post relationships")
        
        # Delete Posts
        logger.info("Deleting posts...")
        deleted_posts = Post.delete().execute()
        logger.info(f"Deleted {deleted_posts:,} posts")
        
        # Delete SubscriptionState
        logger.info("Deleting subscription states...")
        deleted_subscriptions = SubscriptionState.delete().execute()
        logger.info(f"Deleted {deleted_subscriptions:,} subscription states")
        
        # Delete UserCursor
        logger.info("Deleting user cursors...")
        deleted_cursors = UserCursor.delete().execute()
        logger.info(f"Deleted {deleted_cursors:,} user cursors")
        
        # Delete ProfileCache
        logger.info("Deleting profile cache entries...")
        deleted_profiles = ProfileCache.delete().execute()
        logger.info(f"Deleted {deleted_profiles:,} profile cache entries")
        
        # Verify cleanup
        remaining_posts = Post.select().count()
        remaining_feedposts = FeedPost.select().count()
        remaining_subscriptions = SubscriptionState.select().count()
        remaining_cursors = UserCursor.select().count()
        remaining_profiles = ProfileCache.select().count()
        
        total_remaining = remaining_posts + remaining_feedposts + remaining_subscriptions + remaining_cursors + remaining_profiles
        
        if total_remaining == 0:
            logger.info("✅ Database cleanup completed successfully!")
            logger.info("All data has been removed while preserving the schema.")
        else:
            logger.warning(f"⚠️  Some records may remain: {total_remaining} total")
            logger.warning(f"  - Posts: {remaining_posts}")
            logger.warning(f"  - Feed-Post relationships: {remaining_feedposts}")
            logger.warning(f"  - Subscription states: {remaining_subscriptions}")
            logger.warning(f"  - User cursors: {remaining_cursors}")
            logger.warning(f"  - Profile cache entries: {remaining_profiles}")
        
        # Reset any auto-increment sequences (PostgreSQL specific)
        try:
            with db.atomic():
                # Reset sequences for auto-incrementing ID fields
                db.execute_sql("ALTER SEQUENCE IF EXISTS post_id_seq RESTART WITH 1")
                db.execute_sql("ALTER SEQUENCE IF EXISTS feedpost_id_seq RESTART WITH 1")
                db.execute_sql("ALTER SEQUENCE IF EXISTS subscriptionstate_id_seq RESTART WITH 1")
                db.execute_sql("ALTER SEQUENCE IF EXISTS usercursor_id_seq RESTART WITH 1")
                db.execute_sql("ALTER SEQUENCE IF EXISTS profilecache_id_seq RESTART WITH 1")
            logger.info("Reset auto-increment sequences")
        except Exception as e:
            logger.debug(f"Note: Could not reset sequences (this is normal for some databases): {e}")
        
    except Exception as e:
        logger.error(f"Error during database cleanup: {e}")
        sys.exit(1)
    
    finally:
        # Close database connection
        if not db.is_closed():
            db.close()
            logger.info("Database connection closed")

def show_table_info():
    """Show information about database tables (schema preserved)"""
    try:
        if db.is_closed():
            db.connect()
        
        print("\n📋 Database Schema Information:")
        print("=" * 50)
        
        tables_info = [
            ("post", "Posts from Bluesky firehose"),
            ("feedpost", "Many-to-many relationship between posts and feeds"),
            ("subscriptionstate", "Track firehose cursor state"),
            ("usercursor", "Track user pagination cursors per feed"),
            ("profilecache", "Cached user profile data from Bluesky API")
        ]
        
        for table_name, description in tables_info:
            print(f"Table: {table_name}")
            print(f"  Description: {description}")
            print(f"  Status: Schema preserved ✅")
        
        print("\nThe database is ready to receive new data when the feed engine starts.")
        
    except Exception as e:
        logger.error(f"Error showing table info: {e}")
    finally:
        if not db.is_closed():
            db.close()

if __name__ == "__main__":
    print("🧹 Database Cleanup Tool")
    print("=" * 30)
    print("This tool will remove all data from the database while preserving the schema.")
    print("Includes: Posts, Feed relationships, Subscriptions, Cursors, and Profile cache.")
    print()
    
    try:
        clean_database()
        show_table_info()
        
    except KeyboardInterrupt:
        print("\n\nOperation cancelled by user")
        sys.exit(0)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)
