#!/usr/bin/env python3
"""
BlueSky Post Collector for GoEmotions Analysis

This script connects to BlueSky's Jetstream and collects posts, saving them
in the CSV format required by the GoEmotions module (base64-encoded).

Usage:
    python3 collect_bluesky_posts.py [--count COUNT] [--output FILENAME] [--timeout SECONDS]

Features:
    - Connects to BlueSky Jetstream WebSocket
    - Filters for text posts only
    - Encodes posts in base64 for CSV safety
    - Includes progress tracking
    - Handles reconnections automatically
    - Saves posts incrementally to avoid loss

Author: AI Assistant
Date: September 2025
"""

import asyncio
import csv
import base64
import json
import argparse
import signal
import sys
from pathlib import Path
from typing import List, Optional, Set
from datetime import datetime
import time
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

try:
    from jetstream_client import JetStreamClient, JetStreamMessage
    from config import JetStreamConfig
except ImportError as e:
    logger.error(f"Failed to import required modules: {e}")
    logger.error("Make sure you're in the correct directory with jetstream_client.py and config.py")
    sys.exit(1)

class BlueSkyPostCollector:
    """Collects posts from BlueSky Jetstream for GoEmotions analysis."""
    
    def __init__(self, target_count: int = 10000, output_file: str = "bluesky_posts.csv", 
                 timeout_seconds: Optional[int] = None):
        """
        Initialize the post collector.
        
        Args:
            target_count: Number of posts to collect
            output_file: Output CSV filename
            timeout_seconds: Maximum time to run (None for no timeout)
        """
        self.target_count = target_count
        self.output_file = output_file
        self.timeout_seconds = timeout_seconds
        self.collected_posts = []
        self.posts_seen = 0
        self.posts_collected = 0
        self.start_time = time.time()
        self.last_save_time = time.time()
        self.save_interval = 30  # Save progress every 30 seconds
        self.running = True
        self.seen_uris = set()  # Deduplicate posts
        
        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
        
        # Configure JetStream to only get posts
        self.jetstream_config = JetStreamConfig(
            compress=False,  # Disable compression for simplicity
            wanted_collections=["app.bsky.feed.post"],  # Only posts, not likes
            max_message_size_bytes=2 * 1024 * 1024  # 2MB max message size
        )
        
        logger.info(f"Initialized collector: target={target_count}, output={output_file}")
        if timeout_seconds:
            logger.info(f"Timeout: {timeout_seconds} seconds")
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully."""
        logger.info(f"Received signal {signum}, shutting down gracefully...")
        self.running = False
    
    def _encode_post(self, text: str) -> str:
        """Encode post text to base64 for CSV safety."""
        try:
            encoded_bytes = base64.b64encode(text.encode('utf-8'))
            return encoded_bytes.decode('utf-8')
        except Exception as e:
            logger.warning(f"Failed to encode post: {e}")
            return ""
    
    def _extract_post_text(self, message: JetStreamMessage) -> Optional[str]:
        """Extract text content from a JetStream message."""
        try:
            if not message.commit or message.kind != 'commit':
                return None
            
            # Check if this is a post creation
            operation = message.commit.get('operation')
            collection = message.commit.get('collection')
            record = message.commit.get('record', {})
            
            if (operation == 'create' and 
                collection == 'app.bsky.feed.post' and 
                record.get('$type') == 'app.bsky.feed.post'):
                
                text = record.get('text', '').strip()
                
                # Filter out empty posts, very short posts, and posts with only URLs/mentions
                if not text or len(text) < 10:
                    return None
                
                # Skip posts that are mostly URLs (spam-like)
                words = text.split()
                url_count = sum(1 for word in words if word.startswith(('http', 'www.')))
                if url_count > len(words) / 3 and len(words) > 2:
                    return None
                
                # Skip posts that are mostly mentions (spam-like)
                mention_count = sum(1 for word in words if word.startswith('@'))
                if mention_count > len(words) / 2 and len(words) > 2:
                    return None
                
                # Check for duplicate based on text content (simple dedup)
                text_hash = hash(text.lower())
                if text_hash in self.seen_uris:
                    return None
                
                self.seen_uris.add(text_hash)
                return text
            
            return None
            
        except Exception as e:
            logger.debug(f"Error extracting post text: {e}")
            return None
    
    def _save_posts(self, final_save: bool = False):
        """Save collected posts to CSV file."""
        if not self.collected_posts and not final_save:
            return
        
        try:
            # Write to CSV
            mode = 'w' if not Path(self.output_file).exists() else 'a'
            write_header = mode == 'w'
            
            with open(self.output_file, mode, encoding='utf-8', newline='') as f:
                writer = csv.writer(f)
                
                if write_header:
                    writer.writerow(['encoded_post'])  # Header
                
                for encoded_post in self.collected_posts:
                    writer.writerow([encoded_post])
            
            logger.info(f"Saved {len(self.collected_posts)} posts to {self.output_file}")
            self.collected_posts.clear()  # Clear buffer after saving
            self.last_save_time = time.time()
            
        except Exception as e:
            logger.error(f"Failed to save posts: {e}")
    
    def _print_progress(self):
        """Print collection progress."""
        elapsed = time.time() - self.start_time
        rate = self.posts_seen / elapsed if elapsed > 0 else 0
        collected_rate = self.posts_collected / elapsed if elapsed > 0 else 0
        
        # Calculate ETA
        if collected_rate > 0:
            remaining = self.target_count - self.posts_collected
            eta_seconds = remaining / collected_rate
            eta_str = f"{int(eta_seconds//3600):02d}:{int((eta_seconds%3600)//60):02d}:{int(eta_seconds%60):02d}"
        else:
            eta_str = "unknown"
        
        logger.info(
            f"Progress: {self.posts_collected}/{self.target_count} collected "
            f"({self.posts_seen} seen) | "
            f"Rate: {rate:.1f} seen/s, {collected_rate:.1f} collected/s | "
            f"ETA: {eta_str}"
        )
    
    async def collect_posts(self):
        """Main collection loop."""
        logger.info("Starting post collection from BlueSky Jetstream...")
        
        client = JetStreamClient(self.jetstream_config)
        
        try:
            progress_interval = 10  # Print progress every 10 seconds
            last_progress_time = time.time()
            
            # Check for timeout
            async def check_timeout():
                if self.timeout_seconds:
                    await asyncio.sleep(self.timeout_seconds)
                    logger.info(f"Timeout reached ({self.timeout_seconds}s), stopping collection...")
                    self.running = False
            
            # Start timeout task if specified
            timeout_task = None
            if self.timeout_seconds:
                timeout_task = asyncio.create_task(check_timeout())
            
            # Main collection loop
            async for message in client.messages():
                if not self.running:
                    break
                
                self.posts_seen += 1
                
                # Extract post text
                post_text = self._extract_post_text(message)
                if post_text:
                    # Encode for CSV
                    encoded_post = self._encode_post(post_text)
                    if encoded_post:
                        self.collected_posts.append(encoded_post)
                        self.posts_collected += 1
                        
                        # Log interesting posts occasionally
                        if self.posts_collected % 100 == 0:
                            preview = post_text[:80] + "..." if len(post_text) > 80 else post_text
                            logger.debug(f"Sample post #{self.posts_collected}: {preview}")
                
                # Check if we've reached our target
                if self.posts_collected >= self.target_count:
                    logger.info(f"Target of {self.target_count} posts reached!")
                    break
                
                # Print progress periodically
                current_time = time.time()
                if current_time - last_progress_time >= progress_interval:
                    self._print_progress()
                    last_progress_time = current_time
                
                # Save progress periodically
                if current_time - self.last_save_time >= self.save_interval:
                    self._save_posts()
                
                # Yield control to allow other tasks
                await asyncio.sleep(0)
            
            # Cancel timeout task if it exists
            if timeout_task and not timeout_task.done():
                timeout_task.cancel()
                
        except KeyboardInterrupt:
            logger.info("Collection interrupted by user")
        except Exception as e:
            logger.error(f"Error during collection: {e}")
        finally:
            # Final save
            self._save_posts(final_save=True)
            await client.close()
        
        # Final statistics
        elapsed = time.time() - self.start_time
        logger.info(f"Collection complete!")
        logger.info(f"Collected: {self.posts_collected} posts")
        logger.info(f"Seen: {self.posts_seen} total messages")
        logger.info(f"Time: {elapsed:.1f} seconds")
        logger.info(f"Rate: {self.posts_collected/elapsed:.1f} posts/second")
        logger.info(f"Output: {self.output_file}")
        
        return self.posts_collected

def create_sample_analysis(csv_file: str, sample_size: int = 100):
    """Create a small sample for quick GoEmotions analysis."""
    if not Path(csv_file).exists():
        logger.error(f"File {csv_file} not found")
        return
    
    sample_file = csv_file.replace('.csv', '_sample.csv')
    
    try:
        with open(csv_file, 'r', encoding='utf-8') as infile:
            reader = csv.reader(infile)
            header = next(reader)  # Skip header
            
            posts = list(reader)
            
        # Take a random sample
        import random
        random.shuffle(posts)
        sample_posts = posts[:sample_size]
        
        with open(sample_file, 'w', encoding='utf-8', newline='') as outfile:
            writer = csv.writer(outfile)
            writer.writerow(header)
            writer.writerows(sample_posts)
        
        logger.info(f"Created sample file: {sample_file} with {len(sample_posts)} posts")
        logger.info(f"You can analyze it with: python3 test_goemotions.py {sample_file} {sample_file.replace('.csv', '_results.csv')}")
        
    except Exception as e:
        logger.error(f"Failed to create sample: {e}")

def main():
    """Main function."""
    parser = argparse.ArgumentParser(
        description="Collect BlueSky posts for GoEmotions humor analysis"
    )
    parser.add_argument(
        "--count", "-c", type=int, default=10000,
        help="Number of posts to collect (default: 10000)"
    )
    parser.add_argument(
        "--output", "-o", default="bluesky_posts.csv",
        help="Output CSV filename (default: bluesky_posts.csv)"
    )
    parser.add_argument(
        "--timeout", "-t", type=int,
        help="Maximum time to run in seconds (default: no timeout)"
    )
    parser.add_argument(
        "--sample", "-s", type=int, default=0,
        help="Create a sample file with N posts for quick testing (default: 0, no sample)"
    )
    parser.add_argument(
        "--verbose", "-v", action="store_true",
        help="Enable verbose logging"
    )
    
    args = parser.parse_args()
    
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    
    # Validate arguments
    if args.count <= 0:
        logger.error("Count must be positive")
        return
    
    if args.timeout and args.timeout <= 0:
        logger.error("Timeout must be positive")
        return
    
    # Check if output file already exists
    if Path(args.output).exists():
        response = input(f"File {args.output} already exists. Append to it? (y/N): ")
        if response.lower() != 'y':
            logger.info("Collection cancelled")
            return
    
    try:
        # Create collector and run
        collector = BlueSkyPostCollector(
            target_count=args.count,
            output_file=args.output,
            timeout_seconds=args.timeout
        )
        
        collected = asyncio.run(collector.collect_posts())
        
        # Create sample if requested
        if args.sample > 0 and collected > 0:
            create_sample_analysis(args.output, args.sample)
        
        logger.info("Post collection completed successfully!")
        
    except Exception as e:
        logger.error(f"Collection failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
