"""
User Profile Management Module for Bluesky Feed Generator

This module manages user profile information with database caching,
rate limiting, and exponential backoff for API requests.
"""

import time
import requests
import re
import logging
import queue
import threading
import asyncio
import concurrent.futures
from datetime import datetime, timezone, timedelta
from typing import Dict, Any, Optional, Tuple, List
from dataclasses import dataclass, field
from functools import lru_cache

logger = logging.getLogger(__name__)

@dataclass
class ProfileData:
    """Container for user profile data"""
    did: str
    handle: str = ""
    followers: int = 0
    following: int = 0
    posts: int = 0
    recent_posts_count: int = 0
    recent_posts_likes: int = 0
    recent_posts_english: bool = False
    recent_posts_hashtags: int = 0
    account_suspended: bool = False
    cached_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization"""
        return {
            'did': self.did,
            'handle': self.handle,
            'followers': self.followers,
            'following': self.following,
            'posts': self.posts,
            'recent_posts_count': self.recent_posts_count,
            'recent_posts_likes': self.recent_posts_likes,
            'recent_posts_english': self.recent_posts_english,
            'recent_posts_hashtags': self.recent_posts_hashtags,
            'account_suspended': self.account_suspended,
            'cached_at': self.cached_at.isoformat()
        }

@dataclass
class ProfilerStats:
    """Statistics for profiler performance"""
    requests_processed: int = 0
    cache_hits: int = 0
    cache_misses: int = 0
    api_requests: int = 0
    api_errors: int = 0
    api_429_errors: int = 0
    profiles_not_found: int = 0
    profiles_suspended: int = 0
    total_api_time: float = 0.0
    total_processing_time: float = 0.0
    queue_size: int = 0
    
    def get_stats(self) -> Dict[str, Any]:
        """Get stats as dictionary"""
        avg_api_time = self.total_api_time / max(self.api_requests, 1)
        avg_processing_time = self.total_processing_time / max(self.requests_processed, 1)
        cache_hit_rate = self.cache_hits / max(self.cache_hits + self.cache_misses, 1)
        
        return {
            'requests_processed': self.requests_processed,
            'cache_hits': self.cache_hits,
            'cache_misses': self.cache_misses,
            'cache_hit_rate': f"{cache_hit_rate:.2%}",
            'api_requests': self.api_requests,
            'api_errors': self.api_errors,
            'api_429_errors': self.api_429_errors,
            'profiles_not_found': self.profiles_not_found,
            'profiles_suspended': self.profiles_suspended,
            'avg_api_time': f"{avg_api_time:.3f}s",
            'avg_processing_time': f"{avg_processing_time:.3f}s",
            'queue_size': self.queue_size
        }

class Profiler:
    """
    User profile management with caching and rate limiting
    """
    
    def __init__(self, config, feed_engine=None):
        self.config = config.profiler
        self.feed_engine = feed_engine
        self.running = False
        
        # Queue and worker management
        self.processing_queue = queue.Queue(maxsize=self.config.max_queue_size)
        self.executor = None
        self._processing_task = None
        self._thread_local = threading.local()
        
        # Statistics
        self.stats = ProfilerStats()
        self.start_time = datetime.now(timezone.utc)
        self._stats_lock = threading.Lock()  # For thread-safe stats updates
        
        # In-memory cache for hot profiles (reduces DB queries)
        self._memory_cache: Dict[str, Tuple[ProfileData, datetime]] = {}
        self._memory_cache_max_size = 1000
        self._memory_cache_ttl = 300  # 5 minutes for memory cache
        self._memory_cache_lock = threading.Lock()
        
        # Global rate limiting coordination
        self._last_api_call = 0.0
        self._api_call_lock = threading.Lock()
        self._rate_limit_until = 0.0  # Global rate limit backoff
        
        # API endpoints and session
        self.profile_url = "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile"
        self.feed_url = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
        
        logger.info(f"Profiler initialized - enabled: {self.config.enabled}, "
                   f"workers: {self.config.worker_threads}, "
                   f"cache TTL: {self.config.cache_ttl_seconds}s")
    
    def _get_thread_local_session(self) -> requests.Session:
        """Get thread-local HTTP session"""
        if not hasattr(self._thread_local, 'session'):
            session = requests.Session()
            session.headers.update({
                'User-Agent': 'BlueSky-Feed-Profiler/1.0'
            })
            self._thread_local.session = session
        return self._thread_local.session
    
    def _start_processing_executor(self):
        """Start the thread pool executor"""
        if self.executor is None:
            self.executor = concurrent.futures.ThreadPoolExecutor(
                max_workers=self.config.worker_threads,
                thread_name_prefix="ProfilerWorker"
            )
            logger.info(f"Started profiler thread pool with {self.config.worker_threads} workers")
    
    def _stop_processing_executor(self):
        """Stop the thread pool executor"""
        if self.executor:
            logger.info("Shutting down profiler thread pool...")
            self.executor.shutdown(wait=True)
            self.executor = None
            logger.info("Profiler thread pool shut down")
    
    async def _start_queue_processor(self):
        """Start the async task that processes the queue"""
        if self._processing_task is None:
            logger.info("Creating profiler queue processing task...")
            self._processing_task = asyncio.create_task(self._process_queue_continuously())
            logger.info(f"Profiler queue processing task created: {self._processing_task}")
            # Give it a moment to start
            await asyncio.sleep(0.01)
            logger.info(f"Profiler queue processing task status: done={self._processing_task.done()}, cancelled={self._processing_task.cancelled()}")
        else:
            logger.info("Profiler queue processing task already exists")
    
    async def _stop_queue_processor(self):
        """Stop the queue processing task"""
        if self._processing_task:
            logger.info("Stopping profiler queue processing task...")
            self._processing_task.cancel()
            try:
                await self._processing_task
            except asyncio.CancelledError:
                pass
            self._processing_task = None
            logger.info("Profiler queue processing task stopped")
    
    async def _process_queue_continuously(self):
        """Continuously process items from the queue using the thread pool"""
        loop = asyncio.get_event_loop()
        logger.info("Profiler queue processor started and entering main loop")
        
        while self.running:
            try:
                # Update queue size in stats (less frequently)
                self.stats.queue_size = self.processing_queue.qsize()
                
                # Process multiple posts in a batch to reduce overhead
                posts_to_process = []
                batch_size = min(10, self.processing_queue.qsize())  # Process up to 10 at once
                
                if batch_size == 0:
                    # No posts available, very short sleep
                    await asyncio.sleep(0.001)  # 1ms instead of 10ms
                    continue
                
                # Collect a batch of posts without blocking
                for _ in range(batch_size):
                    try:
                        post_data = self.processing_queue.get_nowait()
                        posts_to_process.append(post_data)
                        self.processing_queue.task_done()
                    except queue.Empty:
                        break
                
                # Process the batch
                for post_data in posts_to_process:
                    if self.executor and self.running:
                        try:
                            future = loop.run_in_executor(
                                self.executor,
                                self._process_post_sync,
                                post_data
                            )
                            # Don't wait for completion - let it run in background
                            asyncio.create_task(self._handle_processing_result(future))
                        except RuntimeError as e:
                            if "cannot schedule new futures" in str(e):
                                logger.debug("Executor shutting down, dropping post")
                                break
                            else:
                                raise
                    else:
                        logger.warning(f"Executor not available (executor={self.executor}, running={self.running})")
                        break
                
            except Exception as e:
                logger.error(f"Error in profiler queue processor: {e}", exc_info=True)
                await asyncio.sleep(0.01)
    
    async def _handle_processing_result(self, future):
        """Handle the result of a processing task"""
        try:
            await future
        except Exception as e:
            logger.error(f"Error in profiler post processing: {e}", exc_info=True)
            self.stats.api_errors += 1
    
    def _process_post_sync(self, post_data: Dict):
        """Synchronous post processing (called from worker threads)"""
        start_time = time.time()
        
        try:
            # Skip processing if profiler is disabled
            if not self.config.enabled:
                # Pass directly to feed engine without profiling
                if self.feed_engine:
                    self.feed_engine._enqueue_post(post_data)
                return
            
            # Extract DID from post
            did = post_data.get('did')
            if not did:
                logger.debug("Post missing DID, skipping profiling")
                if self.feed_engine:
                    self.feed_engine._enqueue_post(post_data)
                return
            
            # Fast path: Check cache first without API calls
            cached_profile = self._get_cached_profile(did)
            if cached_profile and self._is_cache_valid(cached_profile):
                # Cache hit - use cached data immediately
                post_data['profile'] = cached_profile.to_dict()
                
                # Update stats (batch update to reduce lock contention)
                with self._stats_lock:
                    self.stats.cache_hits += 1
                    self.stats.requests_processed += 1
                
                # Forward to feed engine immediately
                if self.feed_engine:
                    self.feed_engine._enqueue_post(post_data)
                return
            
            # Cache miss - need to fetch from API (slower path)
            cache_miss_stats_update = True
            
            # Check if we're in cache-only mode
            if self.config.cache_only_mode:
                # In cache-only mode, don't make API calls - just use minimal profile
                post_data['profile'] = {
                    'did': did,
                    'handle': 'unknown',
                    'followers': 0,
                    'following': 0,
                    'posts': 0,
                    'recent_posts_count': 0,
                    'recent_posts_likes': 0,
                    'recent_posts_english': False,
                    'recent_posts_hashtags': 0,
                    'account_suspended': False,
                    'cached_at': datetime.now(timezone.utc).isoformat()
                }
            else:
                # Normal mode - fetch from API
                profile_data = self._fetch_profile_from_api(did)
                
                # Add profile data to post
                if profile_data:
                    post_data['profile'] = profile_data.to_dict()
                    # Cache the result for future use
                    self._cache_profile(profile_data)
                else:
                    # Add minimal profile data if we couldn't get it
                    post_data['profile'] = {
                        'did': did,
                        'handle': 'unknown',
                        'followers': 0,
                        'following': 0,
                        'posts': 0,
                        'recent_posts_count': 0,
                        'recent_posts_likes': 0,
                        'recent_posts_english': False,
                        'recent_posts_hashtags': 0,
                        'account_suspended': False,
                        'cached_at': datetime.now(timezone.utc).isoformat()
                    }
            
            # Forward to feed engine
            if self.feed_engine:
                self.feed_engine._enqueue_post(post_data)
            
            # Update stats (batch update at the end)
            with self._stats_lock:
                if cache_miss_stats_update:
                    self.stats.cache_misses += 1
                self.stats.requests_processed += 1
                self.stats.total_processing_time += (time.time() - start_time)
            
        except Exception as e:
            logger.error(f"Error processing post in profiler worker: {e}", exc_info=True)
            # Forward to feed engine even if profiling failed
            if self.feed_engine:
                self.feed_engine._enqueue_post(post_data)
    
    def _get_profile_data(self, did: str) -> Optional[ProfileData]:
        """Get profile data from cache or API"""
        # Check database cache first
        cached_profile = self._get_cached_profile(did)
        if cached_profile and self._is_cache_valid(cached_profile):
            self.stats.cache_hits += 1
            return cached_profile
        
        self.stats.cache_misses += 1
        
        # Fetch from API with exponential backoff
        profile_data = self._fetch_profile_from_api(did)
        
        # Cache the result (even if it's None/not found)
        if profile_data:
            self._cache_profile(profile_data)
        
        return profile_data
    
    def _get_cached_profile(self, did: str) -> Optional[ProfileData]:
        """Get profile from memory cache first, then database cache"""
        # Check memory cache first
        with self._memory_cache_lock:
            if did in self._memory_cache:
                profile_data, cached_time = self._memory_cache[did]
                # Check if memory cache entry is still valid
                if (datetime.now(timezone.utc) - cached_time).total_seconds() < self._memory_cache_ttl:
                    return profile_data
                else:
                    # Remove expired entry
                    del self._memory_cache[did]
        
        # Check database cache
        try:
            from database import db, ProfileCache
            
            # Use simple select without atomic for read-only operations
            try:
                cached = ProfileCache.select().where(ProfileCache.did == did).first()
                if cached:
                    profile_data = ProfileData(
                        did=cached.did,
                        handle=cached.handle,
                        followers=cached.followers,
                        following=cached.following,
                        posts=cached.posts,
                        recent_posts_count=cached.recent_posts_count,
                        recent_posts_likes=cached.recent_posts_likes,
                        recent_posts_english=cached.recent_posts_english,
                        recent_posts_hashtags=cached.recent_posts_hashtags,
                        account_suspended=cached.account_suspended,
                        cached_at=cached.cached_at
                    )
                    
                    # Add to memory cache for future fast access
                    self._add_to_memory_cache(did, profile_data)
                    return profile_data
                else:
                    return None
            except Exception as query_error:
                logger.debug(f"Cache query error for {did}: {query_error}")
                return None
        except ImportError:
            logger.warning("Database not available for profile caching")
            return None
        except Exception as e:
            logger.error(f"Error getting cached profile for {did}: {e}")
            return None
    
    def _add_to_memory_cache(self, did: str, profile_data: ProfileData):
        """Add profile to memory cache with LRU eviction"""
        with self._memory_cache_lock:
            # Simple LRU: if cache is full, remove oldest entry
            if len(self._memory_cache) >= self._memory_cache_max_size:
                # Remove the oldest entry (first item in dict)
                oldest_did = next(iter(self._memory_cache))
                del self._memory_cache[oldest_did]
            
            self._memory_cache[did] = (profile_data, datetime.now(timezone.utc))
    
    def _is_cache_valid(self, profile_data: ProfileData) -> bool:
        """Check if cached profile data is still valid"""
        if not profile_data.cached_at:
            return False
        
        now = datetime.now(timezone.utc)
        
        # Handle timezone-naive datetime from database
        cached_at = profile_data.cached_at
        if cached_at.tzinfo is None:
            cached_at = cached_at.replace(tzinfo=timezone.utc)
            
        age = now - cached_at
        return age.total_seconds() < self.config.cache_ttl_seconds
    
    def _cache_profile(self, profile_data: ProfileData):
        """Cache profile data in database"""
        try:
            from database import db, ProfileCache
            
            with db.atomic():
                # Use insert with on_conflict for PostgreSQL
                ProfileCache.insert(
                    did=profile_data.did,
                    handle=profile_data.handle,
                    followers=profile_data.followers,
                    following=profile_data.following,
                    posts=profile_data.posts,
                    recent_posts_count=profile_data.recent_posts_count,
                    recent_posts_likes=profile_data.recent_posts_likes,
                    recent_posts_english=profile_data.recent_posts_english,
                    recent_posts_hashtags=profile_data.recent_posts_hashtags,
                    account_suspended=profile_data.account_suspended,
                    cached_at=profile_data.cached_at
                ).on_conflict(
                    conflict_target=[ProfileCache.did],
                    update={
                        ProfileCache.handle: profile_data.handle,
                        ProfileCache.followers: profile_data.followers,
                        ProfileCache.following: profile_data.following,
                        ProfileCache.posts: profile_data.posts,
                        ProfileCache.recent_posts_count: profile_data.recent_posts_count,
                        ProfileCache.recent_posts_likes: profile_data.recent_posts_likes,
                        ProfileCache.recent_posts_english: profile_data.recent_posts_english,
                        ProfileCache.recent_posts_hashtags: profile_data.recent_posts_hashtags,
                        ProfileCache.account_suspended: profile_data.account_suspended,
                        ProfileCache.cached_at: profile_data.cached_at
                    }
                ).execute()
        except ImportError:
            logger.warning("Database not available for profile caching")
        except Exception as e:
            logger.error(f"Error caching profile for {profile_data.did}: {e}")
    
    def _fetch_profile_from_api(self, did: str) -> Optional[ProfileData]:
        """Fetch profile data from Bluesky API with exponential backoff"""
        session = self._get_thread_local_session()
        
        # Get basic profile data
        profile_info = self._fetch_profile_info(session, did)
        if not profile_info:
            return None
        
        # Get recent posts metrics if enabled
        posts_metrics = (0, 0, False, 0)
        if self.config.fetch_posts:
            posts_metrics = self._fetch_posts_metrics(session, did)
        
        return ProfileData(
            did=did,
            handle=profile_info['handle'],
            followers=profile_info['followers'],
            following=profile_info['following'],
            posts=profile_info['posts'],
            recent_posts_count=posts_metrics[0],
            recent_posts_likes=posts_metrics[1],
            recent_posts_english=posts_metrics[2],
            recent_posts_hashtags=posts_metrics[3],
            account_suspended=(profile_info.get('handle') == 'SUSPENDED'),
            cached_at=datetime.now(timezone.utc)
        )
    
    def _fetch_profile_info(self, session: requests.Session, did: str) -> Optional[Dict]:
        """Fetch basic profile info with improved 429 handling"""
        for attempt in range(self.config.max_retries + 1):
            try:
                # Coordinate rate limiting across all workers
                self._wait_for_rate_limit()
                
                start_time = time.time()
                params = {'actor': did}
                response = session.get(self.profile_url, params=params, timeout=15)
                
                api_time = time.time() - start_time
                with self._stats_lock:
                    self.stats.total_api_time += api_time
                    self.stats.api_requests += 1
                
                if response.status_code == 200:
                    data = response.json()
                    return {
                        'handle': data.get('handle', ''),
                        'followers': data.get('followersCount', 0),
                        'following': data.get('followsCount', 0),
                        'posts': data.get('postsCount', 0),
                        'account_suspended': False
                    }
                elif response.status_code == 404:
                    with self._stats_lock:
                        self.stats.profiles_not_found += 1
                    return {
                        'handle': 'NOT_FOUND',
                        'followers': 0,
                        'following': 0,
                        'posts': 0,
                        'account_suspended': False
                    }
                elif response.status_code == 400:
                    # Check if it's an account takedown (suspended account)
                    try:
                        error_data = response.json()
                        if error_data.get('error') == 'AccountTakedown':
                            logger.debug(f"Account suspended for {did}")
                            with self._stats_lock:
                                self.stats.profiles_suspended += 1
                            return {
                                'handle': 'SUSPENDED',
                                'followers': 0,
                                'following': 0,
                                'posts': 0,
                                'account_suspended': True
                            }
                    except:
                        pass
                    
                    # Other 400 errors
                    with self._stats_lock:
                        self.stats.api_errors += 1
                    logger.warning(f"Profile API error for {did}: HTTP 400 - {response.text[:100]}")
                    if attempt < self.config.max_retries:
                        time.sleep(self._calculate_backoff(attempt))
                        continue
                elif response.status_code == 429:
                    # Use improved rate limit handling
                    if self._handle_rate_limit_response(response, attempt, did):
                        continue  # Retry
                    else:
                        return None  # Max retries exceeded
                else:
                    with self._stats_lock:
                        self.stats.api_errors += 1
                    logger.warning(f"Profile API error for {did}: HTTP {response.status_code}")
                    if attempt < self.config.max_retries:
                        time.sleep(self._calculate_backoff(attempt))
                        continue
                
                return None
                
            except requests.RequestException as e:
                with self._stats_lock:
                    self.stats.api_errors += 1
                logger.warning(f"Profile request failed for {did} (attempt {attempt + 1}): {e}")
                if attempt < self.config.max_retries:
                    time.sleep(self._calculate_backoff(attempt))
                    continue
                return None
        
        return None
    
    def _fetch_posts_metrics(self, session: requests.Session, did: str) -> Tuple[int, int, bool, int]:
        """Fetch recent posts metrics with improved 429 handling"""
        for attempt in range(self.config.max_retries + 1):
            try:
                # Coordinate rate limiting across all workers
                self._wait_for_rate_limit()
                
                start_time = time.time()
                params = {
                    'actor': did,
                    'limit': 20,
                    'filter': 'posts_no_replies'
                }
                response = session.get(self.feed_url, params=params, timeout=15)
                
                api_time = time.time() - start_time
                with self._stats_lock:
                    self.stats.total_api_time += api_time
                    self.stats.api_requests += 1
                
                if response.status_code == 200:
                    data = response.json()
                    return self._analyze_posts_data(data.get('feed', []))
                elif response.status_code == 429:
                    # Use improved rate limit handling
                    if self._handle_rate_limit_response(response, attempt, f"posts-{did}"):
                        continue  # Retry
                    else:
                        return (0, 0, False, 0)  # Max retries exceeded
                else:
                    with self._stats_lock:
                        self.stats.api_errors += 1
                    logger.warning(f"Feed API error for {did}: HTTP {response.status_code}")
                    if attempt < self.config.max_retries:
                        time.sleep(self._calculate_backoff(attempt))
                        continue
                
                return (0, 0, False, 0)
                
            except requests.RequestException as e:
                with self._stats_lock:
                    self.stats.api_errors += 1
                logger.warning(f"Feed request failed for {did} (attempt {attempt + 1}): {e}")
                if attempt < self.config.max_retries:
                    time.sleep(self._calculate_backoff(attempt))
                    continue
                return (0, 0, False, 0)
        
        return (0, 0, False, 0)
    
    def _analyze_posts_data(self, feed: List[Dict]) -> Tuple[int, int, bool, int]:
        """Analyze posts data to extract metrics"""
        posts_count = 0
        total_likes = 0
        english_posts = 0
        total_hashtags = 0
        
        for item in feed:
            post = item.get('post', {})
            record = post.get('record', {})
            
            # Skip reposts
            if item.get('reason', {}).get('$type') == 'app.bsky.feed.defs#reasonRepost':
                continue
            
            posts_count += 1
            
            # Get likes count
            like_count = post.get('likeCount', 0)
            total_likes += like_count
            
            # Get text content
            text = record.get('text', '')
            
            # Count hashtags
            total_hashtags += self._count_hashtags(text)
            
            # Check if it's English (and not URL-only)
            if text and not self._is_url_only_post(text):
                detected_lang = self._detect_language(text)
                if detected_lang == 'en':
                    english_posts += 1
        
        # Check if at least 10 posts are English (or proportionally for fewer posts)
        min_english_threshold = min(10, max(1, posts_count // 2))
        is_english_account = english_posts >= min_english_threshold
        
        return (posts_count, total_likes, is_english_account, total_hashtags)
    
    def _calculate_backoff(self, attempt: int) -> float:
        """Calculate exponential backoff delay"""
        backoff = self.config.initial_backoff * (2 ** attempt)
        return min(backoff, self.config.max_backoff)
    
    def _wait_for_rate_limit(self):
        """Coordinate API calls across all worker threads with proper rate limiting"""
        with self._api_call_lock:
            now = time.time()
            
            # Check if we're in a global rate limit backoff period
            if now < self._rate_limit_until:
                wait_time = self._rate_limit_until - now
                logger.debug(f"Waiting {wait_time:.2f}s for global rate limit")
                time.sleep(wait_time)
                now = time.time()
            
            # Ensure minimum delay between API calls (global coordination)
            time_since_last_call = now - self._last_api_call
            if time_since_last_call < self.config.api_delay:
                sleep_time = self.config.api_delay - time_since_last_call
                time.sleep(sleep_time)
                now = time.time()
            
            self._last_api_call = now
    
    def _handle_rate_limit_response(self, response: requests.Response, attempt: int, did: str) -> bool:
        """Handle 429 rate limit response with proper Retry-After header support"""
        if response.status_code != 429:
            return False
            
        self.stats.api_429_errors += 1
        
        # Check for Retry-After header (standard rate limiting)
        retry_after = response.headers.get('Retry-After')
        if retry_after:
            try:
                # Retry-After can be in seconds (int) or HTTP date
                if retry_after.isdigit():
                    backoff_time = int(retry_after)
                else:
                    # Parse HTTP date format if needed
                    backoff_time = self._calculate_backoff(attempt)
            except:
                backoff_time = self._calculate_backoff(attempt)
        else:
            # Fallback to exponential backoff
            backoff_time = self._calculate_backoff(attempt)
        
        # Apply global rate limit if backoff is significant
        if backoff_time > 1.0:
            with self._api_call_lock:
                global_backoff_until = time.time() + backoff_time
                if global_backoff_until > self._rate_limit_until:
                    self._rate_limit_until = global_backoff_until
                    logger.warning(f"Global rate limit applied: {backoff_time:.2f}s for all workers")
        
        if attempt < self.config.max_retries:
            logger.warning(f"Rate limited (429) for {did}, backing off {backoff_time:.2f}s (attempt {attempt + 1})")
            time.sleep(backoff_time)
            return True  # Should retry
        else:
            logger.error(f"Rate limited (429) for {did}, max retries exceeded")
            return False  # Don't retry
    
    # Utility methods from DIDHydrator
    def _detect_language(self, text: str) -> str:
        """Detect the language of the text"""
        try:
            from langdetect import detect, LangDetectException
            
            if len(text.strip()) < 10:
                return 'unknown'
            
            detected = detect(text)
            return detected
            
        except (ImportError, LangDetectException):
            return 'en'
        except Exception:
            return 'en'
    
    def _is_url_only_post(self, text: str) -> bool:
        """Check if post contains only a URL (and whitespace)"""
        if not text or not text.strip():
            return False
        
        clean_text = text.strip()
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, clean_text)
        
        if not urls:
            return False
        
        text_without_urls = re.sub(url_pattern, '', clean_text).strip()
        return len(text_without_urls) < 5
    
    def _count_hashtags(self, text: str) -> int:
        """Count number of hashtags in text"""
        return text.count('#') if text else 0
    
    # Public interface methods
    async def start(self):
        """Start the profiler"""
        if self.running:
            return
        
        self.running = True
        logger.info("Starting profiler...")
        
        if self.config.enabled:
            self._start_processing_executor()
            await self._start_queue_processor()
            logger.info("Profiler started successfully")
        else:
            logger.info("Profiler disabled by configuration - will pass posts through")
    
    async def stop(self):
        """Stop the profiler"""
        if not self.running:
            return
        
        logger.info("Stopping profiler...")
        self.running = False
        
        if self.config.enabled:
            await self._stop_queue_processor()
            self._stop_processing_executor()
        
        logger.info("Profiler stopped")
    
    def enqueue_post(self, post_data: Dict):
        """Enqueue a post for profiling"""
        if not self.running:
            return
            
        try:
            self.processing_queue.put_nowait(post_data)  # Non-blocking
        except queue.Full:
            logger.warning("Profiler queue full, dropping post")
        except Exception as e:
            logger.error(f"Error enqueuing post to profiler: {e}", exc_info=True)
    
    def get_stats(self) -> Dict[str, Any]:
        """Get profiler statistics"""
        runtime = (datetime.now(timezone.utc) - self.start_time).total_seconds()
        base_stats = self.stats.get_stats()
        base_stats.update({
            'enabled': self.config.enabled,
            'worker_threads': self.config.worker_threads,
            'cache_ttl_hours': self.config.cache_ttl_seconds / 3600,
            'runtime_seconds': runtime,
            'running': self.running
        })
        return base_stats
