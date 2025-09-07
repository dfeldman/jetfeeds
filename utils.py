"""
Utility functions for the feed generator
"""
import asyncio
import json
import logging
from datetime import datetime, timedelta
from typing import Dict, List, Any, Optional
import time

logger = logging.getLogger(__name__)

class PerformanceMonitor:
    """Monitor and track performance metrics"""
    
    def __init__(self):
        self.metrics = {}
        self.start_times = {}
    
    def start_timer(self, operation: str):
        """Start timing an operation"""
        self.start_times[operation] = time.time()
    
    def end_timer(self, operation: str):
        """End timing an operation and record the duration"""
        if operation in self.start_times:
            duration = time.time() - self.start_times[operation]
            if operation not in self.metrics:
                self.metrics[operation] = []
            self.metrics[operation].append(duration)
            del self.start_times[operation]
            return duration
        return None
    
    def get_average_time(self, operation: str) -> Optional[float]:
        """Get average time for an operation"""
        if operation in self.metrics and self.metrics[operation]:
            return sum(self.metrics[operation]) / len(self.metrics[operation])
        return None
    
    def get_summary(self) -> Dict[str, Any]:
        """Get performance summary"""
        summary = {}
        for operation, times in self.metrics.items():
            if times:
                summary[operation] = {
                    'count': len(times),
                    'average': sum(times) / len(times),
                    'min': min(times),
                    'max': max(times),
                    'total': sum(times)
                }
        return summary

class RateLimiter:
    """Simple rate limiter for API calls or processing"""
    
    def __init__(self, max_calls: int, time_window: int):
        self.max_calls = max_calls
        self.time_window = time_window
        self.calls = []
    
    async def acquire(self) -> bool:
        """Try to acquire a slot, return True if successful"""
        now = time.time()
        
        # Remove old calls outside the time window
        self.calls = [call_time for call_time in self.calls 
                     if now - call_time < self.time_window]
        
        # Check if we can make another call
        if len(self.calls) < self.max_calls:
            self.calls.append(now)
            return True
        
        return False
    
    async def wait_for_slot(self):
        """Wait until a slot becomes available"""
        while not await self.acquire():
            await asyncio.sleep(0.1)

class BatchProcessor:
    """Process items in batches for efficiency"""
    
    def __init__(self, batch_size: int = 10, max_wait: float = 1.0):
        self.batch_size = batch_size
        self.max_wait = max_wait
        self.batch = []
        self.last_process = time.time()
        self.processor_func = None
    
    async def add_item(self, item: Any):
        """Add an item to the batch"""
        self.batch.append(item)
        
        # Process if batch is full or max wait time exceeded
        if (len(self.batch) >= self.batch_size or 
            time.time() - self.last_process > self.max_wait):
            await self.process_batch()
    
    async def process_batch(self):
        """Process the current batch"""
        if not self.batch:
            return
        
        if self.processor_func:
            try:
                await self.processor_func(self.batch)
            except Exception as e:
                logger.error(f"Batch processing error: {e}")
        
        self.batch = []
        self.last_process = time.time()
    
    def set_processor(self, func):
        """Set the batch processing function"""
        self.processor_func = func
    
    async def flush(self):
        """Force process any remaining items"""
        await self.process_batch()

class TextUtils:
    """Text processing utilities"""
    
    @staticmethod
    def extract_hashtags(text: str) -> List[str]:
        """Extract hashtags from text"""
        import re
        return re.findall(r'#\w+', text.lower())
    
    @staticmethod
    def extract_mentions(text: str) -> List[str]:
        """Extract mentions from text"""
        import re
        return re.findall(r'@\w+', text)
    
    @staticmethod
    def extract_urls(text: str) -> List[str]:
        """Extract URLs from text"""
        import re
        return re.findall(r'https?://\S+', text)
    
    @staticmethod
    def word_count(text: str) -> int:
        """Count words in text"""
        return len(text.split())
    
    @staticmethod
    def reading_time(text: str, wpm: int = 200) -> float:
        """Estimate reading time in minutes"""
        word_count = TextUtils.word_count(text)
        return word_count / wpm
    
    @staticmethod
    def truncate_text(text: str, max_length: int = 100, suffix: str = "...") -> str:
        """Truncate text to maximum length"""
        if len(text) <= max_length:
            return text
        return text[:max_length - len(suffix)] + suffix

class ConfigValidator:
    """Validate configuration settings"""
    
    @staticmethod
    def validate_jetstream_config(config) -> List[str]:
        """Validate JetStream configuration"""
        errors = []
        
        if not config.url or not config.url.startswith('wss://'):
            errors.append("JetStream URL must be a valid WebSocket URL (wss://)")
        
        if config.max_message_size_bytes < 1024:
            errors.append("Max message size must be at least 1024 bytes")
        
        return errors
    
    @staticmethod
    def validate_nlp_config(config) -> List[str]:
        """Validate NLP configuration"""
        errors = []
        
        if config.min_confidence < 0 or config.min_confidence > 1:
            errors.append("Min confidence must be between 0 and 1")
        
        if config.max_text_length < 10:
            errors.append("Max text length must be at least 10 characters")
        
        return errors
    
    @staticmethod
    def validate_feed_config(config) -> List[str]:
        """Validate feed configuration"""
        errors = []
        
        if config.max_feed_size < 10:
            errors.append("Max feed size must be at least 10")
        
        if config.cache_ttl < 60:
            errors.append("Cache TTL must be at least 60 seconds")
        
        return errors

class DataExporter:
    """Export feed data in various formats"""
    
    @staticmethod
    def export_to_json(feeds: List[Any], filename: str):
        """Export feeds to JSON file"""
        data = {
            'exported_at': datetime.utcnow().isoformat(),
            'feeds': []
        }
        
        for feed in feeds:
            feed_data = {
                'id': feed.feed_id,
                'name': feed.name,
                'description': feed.description,
                'posts': []
            }
            
            for post in feed.get_feed(100):  # Export up to 100 posts
                feed_data['posts'].append({
                    'uri': post.uri,
                    'text': post.text,
                    'author': post.author_did,
                    'created_at': post.created_at.isoformat(),
                    'score': post.score
                })
            
            data['feeds'].append(feed_data)
        
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    
    @staticmethod
    def export_to_csv(feed, filename: str):
        """Export a single feed to CSV"""
        import csv
        
        posts = feed.get_feed(1000)  # Export up to 1000 posts
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            fieldnames = ['uri', 'text', 'author', 'created_at', 'score']
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            
            writer.writeheader()
            for post in posts:
                writer.writerow({
                    'uri': post.uri,
                    'text': post.text,
                    'author': post.author_did,
                    'created_at': post.created_at.isoformat(),
                    'score': post.score
                })

class HealthChecker:
    """Health checking utilities"""
    
    def __init__(self, feed_engine):
        self.feed_engine = feed_engine
    
    def check_engine_health(self) -> Dict[str, Any]:
        """Check feed engine health"""
        stats = self.feed_engine.get_engine_stats()
        
        health = {
            'status': 'healthy',
            'issues': []
        }
        
        # Check if engine is running
        if not stats.get('running', False):
            health['status'] = 'unhealthy'
            health['issues'].append('Engine not running')
        
        # Check error rate
        error_rate = stats.get('error_count', 0) / max(stats.get('processed_count', 1), 1)
        if error_rate > 0.1:  # More than 10% errors
            health['status'] = 'degraded'
            health['issues'].append(f'High error rate: {error_rate:.2%}')
        
        # Check processing rate
        rate = stats.get('rate_per_second', 0)
        if rate < 0.1:  # Less than 0.1 posts per second
            health['status'] = 'degraded'
            health['issues'].append(f'Low processing rate: {rate:.2f} posts/sec')
        
        return health
    
    def check_feeds_health(self) -> Dict[str, Any]:
        """Check individual feed health"""
        feed_health = {}
        
        for feed in self.feed_engine.feeds:
            stats = feed.get_stats()
            
            health = {
                'status': 'healthy',
                'post_count': len(feed.posts),
                'inclusion_rate': 0.0,
                'last_update': feed.last_update.isoformat()
            }
            
            # Calculate inclusion rate
            if stats['posts_processed'] > 0:
                health['inclusion_rate'] = stats['posts_included'] / stats['posts_processed']
            
            # Check if feed is receiving content
            if len(feed.posts) == 0 and stats['posts_processed'] > 100:
                health['status'] = 'degraded'
                health['issue'] = 'No posts included despite processing'
            
            # Check last update time
            time_since_update = datetime.utcnow() - feed.last_update
            if time_since_update > timedelta(hours=1):
                health['status'] = 'stale'
                health['issue'] = 'No recent updates'
            
            feed_health[feed.feed_id] = health
        
        return feed_health

# Context manager for performance monitoring
class timed_operation:
    """Context manager for timing operations"""
    
    def __init__(self, monitor: PerformanceMonitor, operation: str):
        self.monitor = monitor
        self.operation = operation
    
    def __enter__(self):
        self.monitor.start_timer(self.operation)
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = self.monitor.end_timer(self.operation)
        if duration and duration > 1.0:  # Log slow operations
            logger.warning(f"Slow operation {self.operation}: {duration:.2f}s")
