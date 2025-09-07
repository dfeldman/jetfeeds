"""
Database models for feed persistence and cursor tracking
"""
from datetime import datetime
import peewee
import os

# Use PostgreSQL for production
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://localhost/bluesky_feeds")

import psycopg2
from playhouse.postgres_ext import PostgresqlExtDatabase, JSONField

# Parse PostgreSQL URL or use default connection
if DATABASE_URL.startswith("postgresql://"):
    db = PostgresqlExtDatabase(DATABASE_URL)
else:
    # Default local PostgreSQL connection
    db = PostgresqlExtDatabase(
        'bluesky_feeds',
        user=os.getenv('PGUSER', 'postgres'),
        password=os.getenv('PGPASSWORD', ''),
        host=os.getenv('PGHOST', 'localhost'),
        port=int(os.getenv('PGPORT', '5432'))
    )
print(f"Using PostgreSQL database: {DATABASE_URL}")


class BaseModel(peewee.Model):
    class Meta:
        database = db


class Post(BaseModel):
    """Stored posts for feeds"""
    uri = peewee.CharField(index=True, unique=True)
    cid = peewee.CharField()
    author_did = peewee.CharField(index=True)
    text = peewee.TextField()
    created_at = peewee.DateTimeField(index=True)
    indexed_at = peewee.DateTimeField(default=datetime.utcnow, index=True)
    reply_parent = peewee.CharField(null=True, default=None)
    reply_root = peewee.CharField(null=True, default=None)
    
    # Feed-specific metadata
    metadata = JSONField(default=dict)


class FeedPost(BaseModel):
    """Many-to-many relationship between posts and feeds"""
    post = peewee.ForeignKeyField(Post, backref='feed_memberships')
    feed_id = peewee.CharField(index=True)
    score = peewee.FloatField(default=0.0, index=True)
    added_at = peewee.DateTimeField(default=datetime.utcnow, index=True)
    
    class Meta:
        indexes = (
            # Compound index for efficient feed queries
            (('feed_id', 'added_at'), False),
            (('feed_id', 'score'), False),
        )


class SubscriptionState(BaseModel):
    """Track firehose cursor state"""
    service = peewee.CharField(unique=True)
    cursor = peewee.BigIntegerField()


class UserCursor(BaseModel):
    """Track user pagination cursors per feed"""
    user_did = peewee.CharField()
    feed_id = peewee.CharField()
    cursor = peewee.CharField()  # Base64 encoded cursor
    last_accessed = peewee.DateTimeField(default=datetime.utcnow)
    
    class Meta:
        indexes = (
            (('user_did', 'feed_id'), True),  # Unique constraint
        )


class ProfileCache(BaseModel):
    """Cache for user profile data"""
    did = peewee.CharField(unique=True, index=True)
    handle = peewee.CharField()
    followers = peewee.IntegerField(default=0)
    following = peewee.IntegerField(default=0)
    posts = peewee.IntegerField(default=0)
    recent_posts_count = peewee.IntegerField(default=0)
    recent_posts_likes = peewee.IntegerField(default=0)
    recent_posts_english = peewee.BooleanField(default=False)
    recent_posts_hashtags = peewee.IntegerField(default=0)
    account_suspended = peewee.BooleanField(default=False)
    cached_at = peewee.DateTimeField(default=datetime.utcnow, index=True)


def init_database():
    """Initialize database and create tables"""
    if db.is_closed():
        db.connect()
    
    db.create_tables([Post, FeedPost, SubscriptionState, UserCursor, ProfileCache], safe=True)
    print("Database initialized successfully")


if __name__ == "__main__":
    init_database()
