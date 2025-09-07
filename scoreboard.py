"""
Scoreboard component that tracks posts and their like counts over time
"""
import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, Optional, List, Set
import threading

logger = logging.getLogger(__name__)

@dataclass
class ScoredPost:
    """A post being tracked in the scoreboard with metadata"""
    did: str
    commit: Dict
    time_us: int
    text: str
    like_count: int = 0
    created_at: datetime = field(default_factory=datetime.utcnow)
    uri: Optional[str] = None
    cid: Optional[str] = None
    
    def __post_init__(self):
        # Extract URI and CID from commit if available
        if self.commit:
            self.uri = self.commit.get('uri')
            self.cid = self.commit.get('cid')

class Scoreboard:
    """
    Scoreboard component that sits between JetStream and Feed Engine.
    Tracks posts and their like counts, then sends expired posts to the profiler.
    """
    
    def __init__(self, config=None, feed_engine=None):
        self.config = config or {}
        self.feed_engine = feed_engine
        self.profiler = getattr(feed_engine, 'profiler', None) if feed_engine else None
        
        # Configuration
        self.retention_seconds = self.config['retention_seconds']  # How long to keep posts in seconds
        self.cleanup_interval_seconds = self.config.get('cleanup_interval_seconds', min(self.retention_seconds, 60))  # How often to clean up - must be < retention
        
        # Storage
        self.posts: Dict[str, ScoredPost] = {}  # CID -> ScoredPost
        self.uri_to_cid: Dict[str, str] = {}   # URI -> CID mapping for like lookups
        self.posts_lock = threading.RLock()    # Thread-safe access
        
        # Statistics
        self.posts_added = 0
        self.posts_expired = 0
        self.likes_processed = 0
        self.likes_matched = 0
        self.likes_orphaned = 0  # Likes for posts we don't have
        
        # Background cleanup task
        self.cleanup_task = None
        self.running = False
        
        logger.info(f"Scoreboard initialized with {self.retention_seconds}s retention, "
                   f"cleanup every {self.cleanup_interval_seconds}s")
    
    async def start(self):
        """Start the background cleanup task"""
        if self.running:
            return
            
        self.running = True
        self.cleanup_task = asyncio.create_task(self._cleanup_loop())
        logger.info("Scoreboard background cleanup started")
    
    async def stop(self):
        """Stop the background cleanup task"""
        self.running = False
        if self.cleanup_task:
            self.cleanup_task.cancel()
            try:
                await self.cleanup_task
            except asyncio.CancelledError:
                pass
        logger.info("Scoreboard stopped")
    
    async def process_message(self, message):
        """
        Process a message from JetStream.
        Posts are stored, likes increment counters.
        """
        try:
            if not message.commit:
                return
            
            collection = message.commit.get('collection')
            
            if collection == 'app.bsky.feed.post':
                await self._process_post(message)
            elif collection == 'app.bsky.feed.like':
                await self._process_like(message)
                
        except Exception as e:
            logger.error(f"Error processing message in scoreboard: {e}", exc_info=True)
    
    async def _process_post(self, message):
        """Process a new post and add it to the scoreboard"""
        try:
            record = message.commit.get('record', {})
            text = record.get('text', '')
            cid = message.commit.get('cid')
            uri = message.commit.get('uri')
            
            if not cid or not text:
                return

            # Create scored post
            scored_post = ScoredPost(
                did=message.did,
                commit=message.commit,
                time_us=message.time_us,
                text=text,
                uri=uri,
                cid=cid
            )

            # Store in scoreboard for like tracking
            with self.posts_lock:
                self.posts[cid] = scored_post
                if uri:
                    self.uri_to_cid[uri] = cid
                self.posts_added += 1

            logger.debug(f"Added post to scoreboard: {cid[:10]}... (total: {len(self.posts)})")

        except Exception as e:
            logger.error(f"Error processing post in scoreboard: {e}", exc_info=True)
    
    async def _process_like(self, message):
        """Process a like and increment the appropriate post's count"""
        try:
            self.likes_processed += 1
            
            record = message.commit.get('record', {})
            subject = record.get('subject', {})
            subject_uri = subject.get('uri')
            subject_cid = subject.get('cid')
            
            if not subject_uri and not subject_cid:
                self.likes_orphaned += 1
                return
            
            # Find the post this like is for
            target_cid = None
            with self.posts_lock:
                if subject_cid and subject_cid in self.posts:
                    target_cid = subject_cid
                elif subject_uri and subject_uri in self.uri_to_cid:
                    target_cid = self.uri_to_cid[subject_uri]
            
            if target_cid:
                with self.posts_lock:
                    if target_cid in self.posts:
                        self.posts[target_cid].like_count += 1
                        self.likes_matched += 1
                        logger.debug(f"Incremented likes for {target_cid[:10]}... to {self.posts[target_cid].like_count}")
                    else:
                        self.likes_orphaned += 1
            else:
                self.likes_orphaned += 1
                
        except Exception as e:
            logger.error(f"Error processing like in scoreboard: {e}", exc_info=True)
    
    async def _cleanup_loop(self):
        """Background loop that cleans up expired posts and sends them to feed engine"""
        while self.running:
            try:
                await asyncio.sleep(self.cleanup_interval_seconds)
                await self._cleanup_expired_posts()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in scoreboard cleanup loop: {e}", exc_info=True)
    
    async def _cleanup_expired_posts(self):
        """Find expired posts and send them to the feed engine"""
        if not self.feed_engine:
            return
        
        now = datetime.utcnow()
        cutoff_time = now - timedelta(seconds=self.retention_seconds)
        expired_posts = []
        
        # Find expired posts
        with self.posts_lock:
            expired_cids = []
            for cid, scored_post in self.posts.items():
                if scored_post.created_at < cutoff_time:
                    expired_posts.append(scored_post)
                    expired_cids.append(cid)
            
            # Remove expired posts from scoreboard
            for cid in expired_cids:
                del self.posts[cid]
                # Also remove from URI mapping
                scored_post = next((p for p in expired_posts if p.cid == cid), None)
                if scored_post and scored_post.uri and scored_post.uri in self.uri_to_cid:
                    del self.uri_to_cid[scored_post.uri]
        
        # Send expired posts to profiler or feed engine
        if expired_posts:
            self.posts_expired += len(expired_posts)
            logger.info(f"Processing {len(expired_posts)} expired posts from scoreboard")
            
            for scored_post in expired_posts:
                try:
                    # Create a post dict compatible with the feed engine
                    post = {
                        'did': scored_post.did,
                        'commit': scored_post.commit,
                        'time_us': scored_post.time_us,
                        'record': {'text': scored_post.text},  # Add record structure
                        'cid': scored_post.cid,
                        'uri': scored_post.uri,
                        'like_count': scored_post.like_count  # Add like count for potential filtering
                    }
                    
                    # Send to profiler if available and enabled, otherwise directly to feed engine
                    if self.profiler and hasattr(self.profiler, 'config') and self.profiler.config.enabled:
                        self.profiler.enqueue_post(post)
                    elif self.feed_engine:
                        # Fallback to direct feed engine if profiler is disabled
                        self.feed_engine._enqueue_post(post)
                    else:
                        logger.warning(f"No profiler or feed engine available for post {scored_post.cid[:10]}...")
                    
                except Exception as e:
                    logger.error(f"Error sending expired post to profiler/feed engine: {e}", exc_info=True)
        
        if expired_posts:
            logger.info(f"Scoreboard cleanup: processed {len(expired_posts)} expired posts, "
                        f"{len(self.posts)} posts remaining")
            
        # Clean up expired posts from tracking
        for expired_post in expired_posts:
            if expired_post.cid in self.posts:
                del self.posts[expired_post.cid]
            if expired_post.uri in self.uri_to_cid:
                del self.uri_to_cid[expired_post.uri]
    
    def get_stats(self) -> Dict:
        """Get scoreboard statistics"""
        with self.posts_lock:
            current_posts = len(self.posts)
            total_likes = sum(post.like_count for post in self.posts.values())
        
        return {
            'posts_in_scoreboard': current_posts,
            'posts_added': self.posts_added,
            'posts_expired': self.posts_expired,
            'likes_processed': self.likes_processed,
            'likes_matched': self.likes_matched,
            'successful_likes': self.likes_matched,  # Alias for clarity in stats
            'likes_orphaned': self.likes_orphaned,
            'total_likes_tracked': total_likes,
            'retention_seconds': self.retention_seconds
        }
