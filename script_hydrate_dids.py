#!/usr/bin/env python3
"""
Bluesky DID Hydrator
Reads collected_dids.csv and enriches it with profile data from the Bluesky API
"""
import csv
import requests
import time
import signal
import sys
from typing import Dict, Set, List, Optional
import os

class DIDHydrator:
    def __init__(self, 
                 input_file: str = "collected_dids.csv",
                 output_file: str = "collected_dids_hydrated.csv",
                 api_delay: float = 0.2,  # 200ms between API calls
                 save_interval: int = 100):
        
        self.input_file = input_file
        self.output_file = output_file
        self.api_delay = api_delay
        self.save_interval = save_interval
        
        self.base_url = "https://public.api.bsky.app/xrpc/app.bsky.actor.getProfile"
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'BlueSky-DID-Hydrator/1.0'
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
            response = self.session.get(self.base_url, params=params, timeout=15)
            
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
                print(f"API error for {did}: HTTP {response.status_code}")
                return None
                
        except requests.RequestException as e:
            print(f"Request failed for {did}: {e}")
            return None
        finally:
            # Rate limiting
            time.sleep(self.api_delay)
            self.api_call_count += 1
    
    def save_data(self):
        """Save current hydrated data to CSV"""
        try:
            with open(self.output_file, 'w', newline='', encoding='utf-8') as f:
                fieldnames = ['did', 'count', 'handle', 'followers', 'following', 'posts']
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
        print(f"API delay: {self.api_delay}s, Save interval: {self.save_interval} calls")
        
        start_time = time.time()
        
        for i, row in enumerate(remaining_dids):
            if not self.running:
                break
            
            did = row['did']
            count = row['count']
            
            print(f"Processing {i+1}/{len(remaining_dids)}: {did} (count: {count})")
            
            # Get profile data from API
            profile_data = self.get_profile_data(did)
            
            if profile_data:
                # Add to hydrated data
                hydrated_row = {
                    'did': did,
                    'count': count,
                    'handle': profile_data['handle'],
                    'followers': profile_data['followers'],
                    'following': profile_data['following'],
                    'posts': profile_data['posts']
                }
                self.hydrated_data.append(hydrated_row)
                self.processed_dids.add(did)
                self.total_processed += 1
                
                print(f"  → @{profile_data['handle']}: {profile_data['followers']} followers")
            else:
                print(f"  → Failed to get data for {did}")
            
            # Save periodically
            if self.api_call_count % self.save_interval == 0:
                print(f"\n--- Saving progress after {self.api_call_count} API calls ---")
                self.save_data()
                
                elapsed = time.time() - start_time
                rate = self.api_call_count / elapsed if elapsed > 0 else 0
                remaining = len(remaining_dids) - i - 1
                eta = remaining / rate if rate > 0 else 0
                
                print(f"Progress: {i+1}/{len(remaining_dids)} ({((i+1)/len(remaining_dids)*100):.1f}%)")
                print(f"API calls: {self.api_call_count}, Rate: {rate:.2f} calls/sec")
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
        print(f"Average rate: {self.api_call_count/elapsed:.2f} calls/sec")

def main():
    hydrator = DIDHydrator()
    
    print("=== Bluesky DID Hydrator ===")
    print("This will enrich collected_dids.csv with profile data from the Bluesky API")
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

    