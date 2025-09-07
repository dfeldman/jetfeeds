"""
Main feed engi# Import feed generators
from feed_generators import (
    PositiveSentimentFeed, NegativeSentimentFeed, NeutralSen        # Topic-specific feeds
        self.feeds.append(TechnologyFeed())
        self.feeds.append(ScienceFeed())
        self.feeds.append(ArtCultureFeed())
        self.feeds.append(NewsEventsFeed())
        
        # Science paper feeds
        self.feeds.append(PhysicsPapersFeed())kuFeed, ShortPoetryFeed,
    SemanticSimilarityFeed, TechnologyFeed, ScienceFeed, ArtCultureFeed, NewsEventsFeed,
    BatchSemanticFeedManager, create_batch_semantic_feeds
)

# Import science paper feeds
from feed_generators.science_feeds import (
    PhysicsPapersFeed, BiologyPapersFeed, ComputerSciencePapersFeed,
    MedicinePapersFeed, ChemistryPapersFeed, MathPapersFeed, PsychologyPapersFeed
)s everything
"""
import asyncio
import queue
import threading
import concurrent.futures
from typing import List, Dict, Any
import logging
from datetime import datetime, timedelta
import time

from config import Config
from jetstream_client import JetStreamClient
from nlp_processor import get_nlp_processor
from prefilter import Prefilter
from scoreboard import Scoreboard
from profiler import Profiler
from trace_data import get_trace_logger

# Import feed generators
from feed_generators import (
    PositiveSentimentFeed, NegativeSentimentFeed, NeutralSentimentFeed,
    HaikuFeed, ShortPoetryFeed,
    SemanticSimilarityFeed, TechnologyFeed, ScienceFeed, ArtCultureFeed, NewsEventsFeed,
    BatchSemanticFeedManager, create_batch_semantic_feeds
)

# # Import new topic feeds
# from feed_generators.topic_feeds import (
#     AntiPoliticsFeed, FoodFeed, PetsFeed, LGBTQFeed, EducationFeed,
#     GardeningFeed, NatureFeed, GamesFeed, MusicFeed
# )

# Import science paper feeds
from feed_generators.science_feeds import (
    PhysicsPapersFeed, BiologyPapersFeed, ComputerSciencePapersFeed,
    MedicinePapersFeed, ChemistryPapersFeed, MathPapersFeed, PsychologyPapersFeed
)

logger = logging.getLogger(__name__)

class FeedEngine:
    """
    Main engine that processes JetStream events and generates feeds
    """
    
    def __init__(self, shutdown_event=None, config=None):
        self.config = config or Config()
        self.jetstream = JetStreamClient(self.config.jetstream)
        self.nlp = get_nlp_processor(self.config)
        self.feeds = []
        
        # Initialize prefilter and scoreboard
        prefilter_config = {
            'skip_replies': True,  
            'min_text_length': 3,   # Very minimal length requirement
            'min_word_count': 1,    # Just need at least 1 word
            'max_hashtags': 10,     # Allow many hashtags
            'allow_mentions': True  # Allow mentions - they're normal social media behavior
        }
        self.prefilter = Prefilter(prefilter_config)
        
        scoreboard_config = {
            'retention_seconds': self.config.processing.scoreboard_retention_seconds,
            'cleanup_interval_seconds': getattr(self.config.processing, 'scoreboard_cleanup_interval', None)
        }
        self.scoreboard = Scoreboard(scoreboard_config, feed_engine=self)
        
        # Initialize profiler
        self.profiler = Profiler(self.config, feed_engine=self)
        
        # Initialize trace logger
        self.trace_logger = get_trace_logger(self.config.trace_data)
        
        # Update scoreboard with profiler reference
        self.scoreboard.profiler = self.profiler
        
        # Initialize batch semantic feed manager
        self.batch_semantic_manager = None
        self.batch_semantic_feeds = []
        
        self._init_feeds()
        
        # External shutdown event (optional)
        self.shutdown_event = shutdown_event or threading.Event()
        
        # Processing queue and workers
        self.processing_queue = queue.Queue()
        self.executor = None  # Will be created in run()
        self.num_workers = self.config.processing.worker_threads
        self.max_queue_size = self.config.processing.max_queue_size
        
        # Thread-local NLP processors for workers
        self._thread_local = threading.local()
        
        # Background task for processing queue
        self._processing_task = None
        
        # Metrics
        self.processed_count = 0
        self.error_count = 0
        self.queued_count = 0  # Only valid posts that made it to the queue
        self.ignored_count = 0  # Posts we never queued (filtered out)
        self.dropped_count = 0  # Posts dropped due to queue management
        self.raw_messages_count = 0  # Total messages received from JetStream
        self.start_time = datetime.utcnow()
        self.running = False
        
        # Performance tracking
        self.last_cleanup = datetime.utcnow()
        self.last_stats_log = datetime.utcnow()
        self.last_queue_clear = datetime.utcnow()
    
    def _init_feeds(self):
        """
        Initialize all feed generators
        
        TO ADD NEW FEEDS:
        1. Import the feed class at the top of this file
        2. Add an instance to this method
        3. Optionally configure any parameters
        """
        
        # Sentiment-based feeds
        self.feeds.append(PositiveSentimentFeed())
        self.feeds.append(NegativeSentimentFeed())
        self.feeds.append(NeutralSentimentFeed())
        
        # Creative content feeds
        self.feeds.append(HaikuFeed())
        self.feeds.append(ShortPoetryFeed())
        
        # Topic-specific feeds
        self.feeds.append(TechnologyFeed())
        self.feeds.append(ScienceFeed())
        self.feeds.append(ArtCultureFeed())
        self.feeds.append(NewsEventsFeed())
        
        # # New topic feeds
        # self.feeds.append(AntiPoliticsFeed())
        # self.feeds.append(FoodFeed())
        # self.feeds.append(PetsFeed())
        # self.feeds.append(LGBTQFeed())
        # self.feeds.append(EducationFeed())
        # self.feeds.append(GardeningFeed())
        # self.feeds.append(NatureFeed())
        # self.feeds.append(GamesFeed())
        # self.feeds.append(MusicFeed())
        
        # Science paper feeds
        self.feeds.append(PhysicsPapersFeed())
        self.feeds.append(BiologyPapersFeed())
        self.feeds.append(ComputerSciencePapersFeed())
        self.feeds.append(MedicinePapersFeed())
        self.feeds.append(ChemistryPapersFeed())
        self.feeds.append(MathPapersFeed())
        self.feeds.append(PsychologyPapersFeed())
        
        # Batch semantic similarity feeds (efficient - single model run for multiple feeds)
        self.batch_semantic_manager, self.batch_semantic_feeds = create_batch_semantic_feeds(self.nlp)
        
        # Add all batch semantic feeds to the main feeds list
        self.feeds.extend(self.batch_semantic_feeds)
        
        logger.info(f"Initialized {len(self.feeds)} feed generators")
        logger.info(f"  Including {len(self.batch_semantic_feeds)} batch semantic feeds")
        for feed in self.feeds:
            logger.info(f"  - {feed.name} ({feed.feed_id})")
    
    def _get_thread_local_nlp(self):
        """Get thread-local NLP processor instance"""
        if not hasattr(self._thread_local, 'nlp'):
            # Ensure we have an event loop in this thread before creating NLP processor
            try:
                asyncio.get_event_loop()
            except RuntimeError:
                # No event loop in this thread, create one
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            # Use the singleton NLP processor instead of creating new instances
            self._thread_local.nlp = get_nlp_processor(self.config)
        return self._thread_local.nlp
    
    def _start_processing_executor(self):
        """Start the thread pool executor for processing posts"""
        if self.executor is None:
            self.executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=self.num_workers,
                thread_name_prefix="FeedWorker"
            )
            logger.info(f"Started thread pool executor with {self.num_workers} workers")
    
    def _stop_processing_executor(self):
        """Stop the thread pool executor"""
        if self.executor:
            logger.info("Shutting down thread pool executor...")
            # Wait for current tasks to complete with a timeout
            self.executor.shutdown(wait=True, timeout=5.0)
            self.executor = None
            logger.info("Thread pool executor shut down")
    
    async def _start_queue_processor(self):
        """Start the async task that processes the queue"""
        if self._processing_task is None:
            self._processing_task = asyncio.create_task(self._process_queue_continuously())
            logger.info("Started queue processing task")
    
    async def _stop_queue_processor(self):
        """Stop the queue processing task"""
        if self._processing_task:
            logger.info("Stopping queue processing task...")
            self._processing_task.cancel()
            try:
                await self._processing_task
            except asyncio.CancelledError:
                pass
            self._processing_task = None
            logger.info("Queue processing task stopped")
    
    async def _process_queue_continuously(self):
        """Continuously process items from the queue using the thread pool"""
        loop = asyncio.get_event_loop()
        
        while self.running and not self.shutdown_event.is_set():
            try:
                # Get post from queue with shorter timeout for more responsive shutdown
                try:
                    post_data = self.processing_queue.get(timeout=0.5)
                except queue.Empty:
                    # Check if we should still be running
                    if not self.running or self.shutdown_event.is_set():
                        break
                    await asyncio.sleep(0.1)
                    continue
                
                # Submit to thread pool for processing
                if self.executor and self.running and not self.shutdown_event.is_set():
                    try:
                        future = loop.run_in_executor(
                            self.executor,
                            self._process_post_sync,
                            post_data
                        )
                        # Don't wait for completion - let it run in background
                        asyncio.create_task(self._handle_processing_result(future))
                    except RuntimeError as e:
                        # Handle case where executor is shutting down
                        if "cannot schedule new futures" in str(e):
                            logger.debug("Executor shutting down, dropping post")
                            break
                        else:
                            raise
                
                # Mark queue task as done
                self.processing_queue.task_done()
                
            except Exception as e:
                logger.error(f"Error in queue processor: {e}", exc_info=True)
                await asyncio.sleep(1)
    
    async def _handle_processing_result(self, future):
        """Handle the result of a processing task"""
        try:
            await future
        except Exception as e:
            logger.error(f"Error in post processing: {e}", exc_info=True)
            self.error_count += 1
    
    def _process_post_sync(self, post_data: Dict):
        """Synchronous post processing (called from worker threads)"""
        try:
            # Check if shutdown was requested
            if self.shutdown_event.is_set():
                return
                
            message, post, text = post_data['message'], post_data['post'], post_data['text']
            
            # Include profile data if it was added by the profiler
            if 'profile' in post_data:
                post['profile'] = post_data['profile']
                
            # Include like_count if it was added by the scoreboard
            if 'like_count' in post_data:
                post['like_count'] = post_data['like_count']
            
            # Clear batch semantic feed caches for this processing cycle
            for feed in self.batch_semantic_feeds:
                feed.clear_cache()
            
            # Get thread-local NLP processor (this will set up event loop if needed)
            thread_nlp = self._get_thread_local_nlp()
            
            # Get the current event loop
            loop = asyncio.get_event_loop()
            
            # Check shutdown again before processing
            if self.shutdown_event.is_set():
                return
            
            # Run NLP analysis
            nlp_result = loop.run_until_complete(thread_nlp.analyze(text))
            
            # Add to relevant feeds
            feeds_added = 0
            feed_scores = {}
            for feed in self.feeds:
                if self.shutdown_event.is_set():
                    break
                try:
                    # Run the async feed.add_post method
                    was_added = loop.run_until_complete(feed.add_post(post, nlp_result))
                    if was_added:
                        feeds_added += 1
                        # Capture the score from the feed stats
                        if hasattr(feed, 'stats') and 'last_score' in feed.stats:
                            feed_scores[feed.feed_id] = feed.stats['last_score']
                except Exception as e:
                    logger.error(f"Error adding post to feed {feed.feed_id}: {e}")
            
            # Log trace data for this post
            try:
                self.trace_logger.log_post(
                    post_data=post_data,
                    nlp_result=nlp_result,
                    feeds_added=feeds_added,
                    feed_scores=feed_scores if feed_scores else None
                )
            except Exception as e:
                logger.error(f"Error logging trace data: {e}")
            
            self.processed_count += 1
            
        except Exception as e:
            self.error_count += 1
            logger.error(f"Error processing post in worker thread: {e}", exc_info=True)
    
    def _manage_queue_size(self):
        """Remove old items if queue is too large"""
        try:
            current_size = self.processing_queue.qsize()
            
            if current_size >= self.max_queue_size:
                # Remove oldest items (approximately 10% of max size)
                items_to_remove = self.max_queue_size // 10
                removed_count = 0
                
                # Get items from queue
                while not self.processing_queue.empty() and removed_count < items_to_remove:
                    try:
                        self.processing_queue.get_nowait()
                        removed_count += 1
                    except queue.Empty:
                        break
                
                if removed_count > 0:
                    self.dropped_count += removed_count
                    logger.warning(f"Removed {removed_count} old posts due to queue size limit")
                        
        except Exception as e:
            logger.error(f"Error managing queue size: {e}")
    
    async def process_post(self, post):
        """
        Process a single post (for testing)
        """
        try:
            # Extract text
            text = post.get('record', {}).get('text', '')
            if not text or len(text.strip()) < 10:  # Skip very short posts
                return
            
            # Run NLP analysis
            nlp_result = await self.nlp.analyze(text)
            
            # Add to relevant feeds (run in parallel for performance)
            tasks = []
            for feed in self.feeds:
                tasks.append(feed.add_post(post, nlp_result))
            
            # Execute all feed additions concurrently
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Log any errors from feed processing
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Error in feed {self.feeds[i].feed_id}: {result}")
            
            self.processed_count += 1
        
        except Exception as e:
            self.error_count += 1
            logger.error(f"Error processing post: {e}", exc_info=True)

    async def process_message(self, message):
        """
        Process a single JetStream message using the new prefilter -> scoreboard -> feed engine pipeline
        """
        try:
            # Count all raw messages received
            self.raw_messages_count += 1
            
            # Step 1: Apply prefilter
            if self.prefilter.should_filter_message(message):
                return  # Message was filtered out
            
            # Step 2: Send to scoreboard for tracking
            await self.scoreboard.process_message(message)
            
        except Exception as e:
            self.error_count += 1
            logger.error(f"Error handling message: {e}", exc_info=True)

    def process_expired_posts(self, posts):
        """Process posts that have expired from the scoreboard"""
        for post in posts:
            try:
                self._enqueue_post(post)
            except Exception as e:
                logger.error(f"Error processing expired post {post.get('cid', 'unknown')}: {e}")
                
    def _enqueue_post(self, post):
        """Enqueue a single post with queue management"""
        try:
            # Manage queue size before adding
            self._manage_queue_size()
            
            # Extract data needed for processing
            text = post.get('record', {}).get('text', '')
            if not text or len(text.strip()) < 10:
                return  # Skip very short posts

            post_data = {
                'message': post,
                'post': post,
                'text': text
            }
            
            # Preserve like_count and profile data if available
            if 'like_count' in post:
                post_data['like_count'] = post['like_count']
            if 'profile' in post:
                post_data['profile'] = post['profile']
            
            # Try to add to queue
            self.processing_queue.put(post_data, block=False)
            self.queued_count += 1
            logger.debug(f"Enqueued post: {post.get('cid', 'unknown')}")
            
        except queue.Full:
            # Queue is full, drop the post
            self.dropped_count += 1
            logger.warning(f"Queue full, dropping post: {post.get('cid', 'unknown')}")
        except Exception as e:
            logger.error(f"Error enqueueing post: {e}")
    
    async def _periodic_maintenance(self):
        """Perform periodic maintenance tasks"""
        now = datetime.utcnow()
        
        # Log statistics every 5 minutes
        if (now - self.last_stats_log).seconds >= 300:
            await self._log_statistics()
            self.last_stats_log = now
        
        # Cleanup old posts every hour
        if (now - self.last_cleanup).seconds >= 3600:
            await self._cleanup_old_posts()
            self.last_cleanup = now
        
        # Perform queue maintenance
        try:
            queue_size = self.processing_queue.qsize()
            logger.debug(f"Queue maintenance check - current size: {queue_size}")
        except Exception as e:
            logger.error(f"Error in periodic maintenance: {e}")
    
    async def _log_statistics(self):
        """Log processing statistics"""
        runtime = (datetime.utcnow() - self.start_time).total_seconds()
        rate = self.processed_count / max(runtime, 1)
        queue_size = self.processing_queue.qsize()
        
        logger.info(
            f"Feed Engine Stats: {self.processed_count} posts processed, "
            f"{self.queued_count} queued, {self.ignored_count} ignored, "
            f"{self.dropped_count} dropped, queue size: {queue_size}, "
            f"{rate:.2f} posts/sec, {self.error_count} errors"
        )
        
        # Log trace logger stats
        try:
            trace_stats = self.trace_logger.get_stats()
            if trace_stats['enabled']:
                logger.info(
                    f"Trace Logger: {trace_stats['posts_logged']} posts logged, "
                    f"{trace_stats['files_created']} files created, "
                    f"{trace_stats['bytes_written']} bytes written"
                )
        except Exception as e:
            logger.error(f"Error getting trace logger stats: {e}")
        
        # Log individual feed stats
        for feed in self.feeds:
            stats = feed.get_stats()
            logger.info(
                f"  {feed.name}: {stats['posts_in_feed']} posts, "
                f"{stats['posts_included']}/{stats['posts_processed']} included"
            )
    
    async def _cleanup_old_posts(self):
        """Clean up old posts from all feeds"""
        logger.info("Starting periodic cleanup of old posts")
        for feed in self.feeds:
            try:
                feed.clear_old_posts(max_age_hours=24)
            except Exception as e:
                logger.error(f"Error cleaning up feed {feed.feed_id}: {e}")
    
    async def run(self):
        """
        Main run loop
        """
        logger.info("Starting Bluesky Feed Engine with JetStream...")
        logger.info(f"Configured for collections: {self.config.jetstream.wanted_collections}")
        logger.info(f"Compression enabled: {self.config.jetstream.compress}")
        logger.info(f"Using {self.num_workers} worker threads for processing")
        
        self.running = True
        
        try:
            # Start processing components
            self._start_processing_executor()
            await self._start_queue_processor()
            
            # Start scoreboard
            await self.scoreboard.start()
            
            # Start profiler
            await self.profiler.start()
            
            # Connect to JetStream
            await self.jetstream.connect()
            logger.info("Connected to JetStream, beginning message processing...")
            
            # Process messages asynchronously to avoid blocking JetStream reader
            message_count = 0
            async for message in self.jetstream.messages():
                if not self.running or self.shutdown_event.is_set():
                    break
                
                # Process message asynchronously without blocking the reader
                asyncio.create_task(self.process_message(message))
                message_count += 1
                
                # Perform periodic maintenance
                if message_count % 1000 == 0:  # Less frequent maintenance since we're processing faster
                    await self._periodic_maintenance()
                
                # Yield control much less frequently since we're not blocking
                if message_count % 100 == 0:
                    await asyncio.sleep(0.001)
                    if not self.running or self.shutdown_event.is_set():
                        break
        
        except KeyboardInterrupt:
            logger.info("Received shutdown signal")
        except Exception as e:
            logger.error(f"Fatal error in feed engine: {e}", exc_info=True)
        finally:
            await self.shutdown()
    
    async def shutdown(self):
        """Graceful shutdown"""
        logger.info("Shutting down feed engine...")
        self.running = False
        
        # Stop scoreboard first
        await self.scoreboard.stop()
        
        # Stop profiler
        await self.profiler.stop()
        
        # Close trace logger
        try:
            self.trace_logger.close()
        except Exception as e:
            logger.error(f"Error closing trace logger: {e}")
        
        # Stop queue processor first to prevent new tasks from being submitted
        await self._stop_queue_processor()
        
        # Then stop the thread pool executor, waiting for current tasks to complete
        self._stop_processing_executor()
        
        try:
            await self.jetstream.close()
        except Exception as e:
            logger.error(f"Error closing JetStream connection: {e}")
        
        # Log final statistics
        await self._log_statistics()
        
        # Process any remaining items in the queue before final shutdown
        await self._process_remaining_queue_items()
        
        logger.info("Feed engine shutdown complete")
    
    async def _process_remaining_queue_items(self):
        """Process any remaining items in the queue during shutdown"""
        remaining_count = self.processing_queue.qsize()
        if remaining_count > 0:
            logger.info(f"Processing {remaining_count} remaining queue items...")
            
            # Process up to 100 remaining items to avoid hanging during shutdown
            processed = 0
            max_items = min(remaining_count, 100)
            
            while processed < max_items and not self.processing_queue.empty():
                try:
                    post_data = self.processing_queue.get_nowait()
                    # Process synchronously during shutdown for simplicity
                    self._process_post_sync(post_data)
                    processed += 1
                    self.processing_queue.task_done()
                except queue.Empty:
                    break
                except Exception as e:
                    logger.error(f"Error processing remaining queue item: {e}")
                    processed += 1
            
            if processed > 0:
                logger.info(f"Processed {processed} remaining queue items during shutdown")
    
    def get_feed(self, feed_id: str, limit: int = 50, sort_by_score: bool = False) -> List[Dict]:
        """
        Get posts from a specific feed
        
        Args:
            feed_id: The ID of the feed to retrieve
            limit: Maximum number of posts to return
            sort_by_score: If True, sort by relevance score. If False, sort by reverse chronological order (newest first)
        """
        for feed in self.feeds:
            if feed.feed_id == feed_id:
                posts = feed.get_feed(limit, sort_by_score)
                return [
                    {
                        'uri': post.uri,
                        'cid': post.cid,
                        'text': post.text,
                        'author': post.author_did,
                        'created_at': post.created_at.isoformat(),
                        'indexed_at': post.indexed_at.isoformat(), 
                        'score': post.score,
                        'metadata': post.metadata
                    }
                    for post in posts
                ]
        return []
    
    def _get_feed_type(self, feed) -> str:
        """
        Determine the feed type based on the feed class
        """
        from feed_generators.semantic_feed import SemanticSimilarityFeed, TopicKeywordFeed
        
        if isinstance(feed, SemanticSimilarityFeed):
            return "semantic"
        elif isinstance(feed, TopicKeywordFeed):
            return "keyword"
        elif hasattr(feed, 'nlp_processor') and feed.nlp_processor:
            return "semantic"
        else:
            # Check if feed uses keyword-based logic by examining class name or methods
            class_name = feed.__class__.__name__.lower()
            if 'keyword' in class_name or 'topic' in class_name:
                return "keyword"
            elif hasattr(feed, 'keywords') or hasattr(feed, 'topic_keywords'):
                return "keyword"
            else:
                return "custom"

    def get_feed_list(self) -> List[Dict]:
        """
        Get list of available feeds with metadata
        """
        return [
            {
                'id': feed.feed_id,
                'name': feed.name,
                'description': feed.description,
                'post_count': feed.get_stats()['posts_in_feed'],  # Use the stats method which handles database vs memory
                'last_update': feed.last_update.isoformat(),
                'stats': feed.get_stats(),
                'type': self._get_feed_type(feed)
            }
            for feed in self.feeds
        ]
    
    def get_engine_stats(self) -> Dict:
        """Get overall engine statistics"""
        runtime = (datetime.utcnow() - self.start_time).total_seconds()
        
        # Get stats from prefilter and scoreboard
        prefilter_stats = self.prefilter.get_stats()
        scoreboard_stats = self.scoreboard.get_stats()
        profiler_stats = self.profiler.get_stats() if self.profiler else {}
        
        return {
            'processed_count': self.processed_count,
            'queued_count': self.queued_count,
            'ignored_count': self.ignored_count,
            'dropped_count': self.dropped_count,
            'queue_size': self.processing_queue.qsize(),
            'error_count': self.error_count,
            'runtime_seconds': runtime,
            'rate_per_second': self.processed_count / max(runtime, 1),
            'feeds_count': len(self.feeds),
            'total_posts_in_feeds': sum(feed.get_stats()['posts_in_feed'] for feed in self.feeds),
            'running': self.running,
            'worker_threads': self.num_workers,
            'executor_active': self.executor is not None,
            # Raw message stats
            'raw_messages_count': self.raw_messages_count,
            'raw_messages_per_second': self.raw_messages_count / max(runtime, 1),
            'prefilter_pass_rate': (self.raw_messages_count - prefilter_stats['prefiltered_count']) / max(self.raw_messages_count, 1) * 100,
            # New stats from prefilter and scoreboard
            'prefiltered_count': prefilter_stats['prefiltered_count'],
            'in_scoreboard': scoreboard_stats['posts_in_scoreboard'],
            'likes_seen': scoreboard_stats['likes_processed'],
            'successful_likes': scoreboard_stats['successful_likes'],
            'scoreboard_expired': scoreboard_stats['posts_expired'],
            'retention_seconds': scoreboard_stats['retention_seconds'],
            # Profiler stats
            'profiler_enabled': profiler_stats.get('enabled', False),
            'profiler_posts_processed': profiler_stats.get('requests_processed', 0),
            'profiler_cache_hits': profiler_stats.get('cache_hits', 0),
            'profiler_cache_misses': profiler_stats.get('cache_misses', 0),
            'profiler_api_calls': profiler_stats.get('api_calls', 0),
            'profiler_queue_size': profiler_stats.get('queue_size', 0)
        }
