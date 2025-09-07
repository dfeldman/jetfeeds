#!/usr/bin/env python3
"""
Bluesky DID Hydrator with Quality Metrics
Reads collected_dids.csv and enriches it with profile data and post quality metrics from the Bluesky API
"""
import csv
import requests
import time
import signal
import sys
import argparse
import re
from typing import Dict, Set, List, Optional, Tuple
import os

class DIDHydrator:
    def __init__(self, 
                 input_file: str = "collected_dids.csv",
                 output_file: str = "collected_dids_hydrated.csv",
                 api_delay: float = 0.3,  # 300ms between API calls (now we make 2 calls per DID)
                 save_interval: int = 50,  # Save every 50 DIDs (100 API calls)
                 fetch_posts: bool = True):
        
        self.input_file = input_file
        self.output_file = output_file
        self.api_delay = api_delay
        self.save_interval = save_interval
        self.fetch_posts = fetch_posts
        
        self.profile_url = "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile"
        self.feed_url = "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed"
        
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'BlueSky-DID-Hydrator/2.0'
        })
        
        self.running = True
        self.processed_dids: Set[str] = set()
        self.hydrated_data: List[Dict] = []
        self.api_call_count = 0
        self.total_processed = 0
        
        # Set up graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully"""
        print(f"\nReceived signal {signum}, shutting down gracefully...")
        self.running = False
    
    def _detect_language(self, text: str) -> str:
        """
        Detect the language of the text
        Returns ISO language code (e.g., 'en', 'es', 'fr')
        """
        try:
            from langdetect import detect, LangDetectException
            
            # Need at least some text for reliable detection
            if len(text.strip()) < 10:
                return 'unknown'
            
            detected = detect(text)
            return detected
            
        except (ImportError, LangDetectException):
            # If detection fails, assume English for backward compatibility
            return 'en'
        except Exception:
            # Any other error, assume English
            return 'en'
    
    def _is_url_only_post(self, text: str) -> bool:
        """Check if post contains only a URL (and whitespace)"""
        if not text or not text.strip():
            return False
        
        # Remove whitespace
        clean_text = text.strip()
        
        # Simple URL regex
        url_pattern = r'https?://[^\s]+'
        urls = re.findall(url_pattern, clean_text)
        
        if not urls:
            return False
        
        # Remove all URLs and see if anything substantial remains
        text_without_urls = re.sub(url_pattern, '', clean_text).strip()
        
        # If less than 5 characters remain after removing URLs, consider it URL-only
        return len(text_without_urls) < 5
    
    def _count_hashtags(self, text: str) -> int:
        """Count number of hashtags (#) in text"""
        return text.count('#') if text else 0
    
    def load_existing_data(self):
        """Load existing hydrated data to avoid re-processing"""
        if not os.path.exists(self.output_file):
            print(f"Output file {self.output_file} does not exist, starting fresh")
            return
        
        try:
            with open(self.output_file, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    did = row['did']
                    self.processed_dids.add(did)
                    self.hydrated_data.append(row)
            
            print(f"Loaded {len(self.processed_dids)} already processed DIDs from {self.output_file}")
            self.total_processed = len(self.processed_dids)
            
        except Exception as e:
            print(f"Error loading existing data: {e}")
            print("Starting fresh...")
    
    def load_input_data(self) -> List[Dict]:
        """Load and sort the input DID data"""
        dids_data = []
        
        try:
            with open(self.input_file, 'r', newline='', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for row in reader:
                    try:
                        row['count'] = int(row['count'])
                        dids_data.append(row)
                    except ValueError:
                        print(f"Skipping row with invalid count: {row}")
            
            # Sort by count (highest first)
            dids_data.sort(key=lambda x: x['count'], reverse=True)
            print(f"Loaded {len(dids_data)} DIDs from {self.input_file}")
            
            return dids_data
            
        except Exception as e:
            print(f"Error loading input file {self.input_file}: {e}")
            sys.exit(1)
    
    def get_profile_data(self, did: str) -> Optional[Dict]:
        """Get profile data from Bluesky API"""
        try:
            params = {'actor': did}
            response = self.session.get(self.profile_url, params=params, timeout=15)
            
            if response.status_code == 200:
                data = response.json()
                return {
                    'handle': data.get('handle', ''),
                    'followers': data.get('followersCount', 0),
                    'following': data.get('followsCount', 0),
                    'posts': data.get('postsCount', 0)
                }
            elif response.status_code == 404:
                # Profile not found, return empty data
                return {
                    'handle': 'NOT_FOUND',
                    'followers': 0,
                    'following': 0,
                    'posts': 0
                }
            else:
                print(f"Profile API error for {did}: HTTP {response.status_code}")
                return None
                
        except requests.RequestException as e:
            print(f"Profile request failed for {did}: {e}")
            return None
        finally:
            # Rate limiting
            time.sleep(self.api_delay)
            self.api_call_count += 1
    
    def get_recent_posts_metrics(self, did: str) -> Tuple[int, int, bool, int]:
        """
        Get recent posts metrics for quality assessment
        Returns: (recent_posts_count, recent_posts_likes, recent_posts_english, recent_posts_hashtags)
        """
        if not self.fetch_posts:
            return 0, 0, False, 0
        
        try:
            params = {
                'actor': did,
                'limit': 20,
                'filter': 'posts_no_replies'  # Only top-level posts, no replies
            }
            response = self.session.get(self.feed_url, params=params, timeout=15)
            
            if response.status_code != 200:
                print(f"Feed API error for {did}: HTTP {response.status_code}")
                return 0, 0, False, 0
            
            data = response.json()
            feed = data.get('feed', [])
            
            posts_count = 0
            total_likes = 0
            english_posts = 0
            total_hashtags = 0
            
            for item in feed:
                post = item.get('post', {})
                record = post.get('record', {})
                
                # Skip if this is a repost (not an original post)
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
            
            # Check if at least 10 posts are English (or if we have fewer than 10 posts, check proportionally)
            min_english_threshold = min(10, max(1, posts_count // 2))
            is_english_account = english_posts >= min_english_threshold
            
            return posts_count, total_likes, is_english_account, total_hashtags
            
        except requests.RequestException as e:
            print(f"Feed request failed for {did}: {e}")
            return 0, 0, False, 0
        finally:
            # Rate limiting
            time.sleep(self.api_delay)
            self.api_call_count += 1
    
    def save_data(self):
        """Save current hydrated data to CSV"""
        try:
            with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
                fieldnames = ['did', 'count', 'handle', 'followers', 'following', 'posts', 
                             'recent_posts_count', 'recent_posts_likes', 'recent_posts_english', 'recent_posts_hashtags']
                writer = csv.DictWriter(f, fieldnames=fieldnames)
                writer.writeheader()
                writer.writerows(self.hydrated_data)
            
            print(f"Saved {len(self.hydrated_data)} records to {self.output_file}")
            
        except Exception as e:
            print(f"Error saving data: {e}")
    
    def process_dids(self):
        """Main processing loop"""
        # Load existing data first
        self.load_existing_data()
        
        # Load input data
        input_data = self.load_input_data()
        
        # Filter out already processed DIDs
        remaining_dids = [row for row in input_data if row['did'] not in self.processed_dids]
        
        print(f"Found {len(remaining_dids)} DIDs remaining to process")
        print(f"Starting hydration process...")
        print(f"API delay: {self.api_delay}s, Save interval: {self.save_interval} DIDs")
        print(f"Post analysis: {'ENABLED' if self.fetch_posts else 'DISABLED'}")
        
        start_time = time.time()
        
        for i, row in enumerate(remaining_dids):
            if not self.running:
                break
            
            did = row['did']
            count = row['count']
            
            print(f"Processing {i+1}/{len(remaining_dids)}: {did} (count: {count})")
            
            # Get profile data from API
            profile_data = self.get_profile_data(did)
            
            if profile_data is None:
                print(f"  → Failed to get profile data for {did}")
                continue
            
            # Get recent posts metrics
            recent_posts_count, recent_posts_likes, recent_posts_english, recent_posts_hashtags = self.get_recent_posts_metrics(did)
            
            # Add to hydrated data
            hydrated_row = {
                'did': did,
                'count': count,
                'handle': profile_data['handle'],
                'followers': profile_data['followers'],
                'following': profile_data['following'],
                'posts': profile_data['posts'],
                'recent_posts_count': recent_posts_count,
                'recent_posts_likes': recent_posts_likes,
                'recent_posts_english': recent_posts_english,
                'recent_posts_hashtags': recent_posts_hashtags
            }
            self.hydrated_data.append(hydrated_row)
            self.processed_dids.add(did)
            self.total_processed += 1
            
            # Print results
            posts_info = ""
            if self.fetch_posts:
                posts_info = f", posts: {recent_posts_count}, likes: {recent_posts_likes}, english: {recent_posts_english}, hashtags: {recent_posts_hashtags}"
            
            print(f"  → @{profile_data['handle']}: {profile_data['followers']} followers{posts_info}")
            
            # Save periodically
            if (i + 1) % self.save_interval == 0:
                print(f"\n--- Saving progress after {i + 1} DIDs ---")
                self.save_data()
                
                elapsed = time.time() - start_time
                rate = (i + 1) / elapsed if elapsed > 0 else 0
                remaining = len(remaining_dids) - i - 1
                eta = remaining / rate if rate > 0 else 0
                
                print(f"Progress: {i+1}/{len(remaining_dids)} ({((i+1)/len(remaining_dids)*100):.1f}%)")
                print(f"API calls: {self.api_call_count}, Processing rate: {rate:.2f} DIDs/sec")
                print(f"Estimated time remaining: {eta/3600:.1f} hours")
                print("--- Continuing ---\n")
        
        # Final save
        print("\nProcessing complete! Performing final save...")
        self.save_data()
        
        elapsed = time.time() - start_time
        print(f"\nFinal Statistics:")
        print(f"Total processed: {self.total_processed} DIDs")
        print(f"API calls made: {self.api_call_count}")
        print(f"Total time: {elapsed/3600:.2f} hours")
        print(f"Average rate: {self.total_processed/elapsed:.2f} DIDs/sec")

def main():
    parser = argparse.ArgumentParser(description='Hydrate Bluesky DIDs with profile and quality metrics')
    parser.add_argument('--input', default='collected_dids.csv', help='Input CSV file with DIDs')
    parser.add_argument('--output', default='collected_dids_hydrated.csv', help='Output CSV file')
    parser.add_argument('--no-posts', action='store_true', help='Skip post analysis (faster)')
    parser.add_argument('--delay', type=float, default=0.3, help='Delay between API calls (seconds)')
    parser.add_argument('--save-interval', type=int, default=50, help='Save every N processed DIDs')
    
    args = parser.parse_args()
    
    hydrator = DIDHydrator(
        input_file=args.input,
        output_file=args.output,
        api_delay=args.delay,
        save_interval=args.save_interval,
        fetch_posts=not args.no_posts
    )
    
    print("=== Bluesky DID Hydrator with Quality Metrics ===")
    print("This will enrich collected_dids.csv with profile data and post quality metrics")
    print("Press Ctrl+C to stop gracefully at any time")
    print()
    
    try:
        hydrator.process_dids()
    except KeyboardInterrupt:
        print("\nKeyboard interrupt received")
    except Exception as e:
        print(f"Unexpected error: {e}")
    finally:
        print("Script finished.")

if __name__ == "__main__":
    main()

    