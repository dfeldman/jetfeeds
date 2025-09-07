#!/usr/bin/env python3
"""
Bluesky Top Users Scraper
Downloads the top N users from Bluesky by follower count.
"""

import requests
import json
import time
import csv
from typing import List, Dict, Optional
import argparse


class BlueSkyAPI:
    def __init__(self, base_url: str = "https://bsky.social"):
        self.base_url = base_url
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'BlueSky-Scraper/1.0'
        })
        self.access_token = None
        self.did = None
    
    def authenticate(self, identifier: str, password: str) -> bool:
        """Authenticate with Bluesky using credentials."""
        url = f"{self.base_url}/xrpc/com.atproto.server.createSession"
        
        data = {
            'identifier': identifier,
            'password': password
        }
        
        try:
            response = self.session.post(url, json=data)
            response.raise_for_status()
            
            auth_data = response.json()
            self.access_token = auth_data.get('accessJwt')
            self.did = auth_data.get('did')
            
            # Add auth header to session
            self.session.headers.update({
                'Authorization': f'Bearer {self.access_token}'
            })
            
            print(f"✓ Authenticated as {identifier}")
            return True
            
        except requests.RequestException as e:
            print(f"Authentication failed: {e}")
            return False
    
    def search_users(self, query: str = "", cursor: Optional[str] = None, limit: int = 100) -> Dict:
        """
        Search for users using the searchActors endpoint.
        """
        url = f"{self.base_url}/xrpc/app.bsky.actor.searchActors"
        
        params = {
            'q': query,  # Use 'q' parameter instead of 'term'
            'limit': limit
        }
        
        if cursor:
            params['cursor'] = cursor
            
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Error fetching users: {e}")
            return {}
    
    def get_popular_feeds(self, cursor: Optional[str] = None, limit: int = 50) -> Dict:
        """Get popular feeds which often contain high-follower users."""
        url = f"{self.base_url}/xrpc/app.bsky.unspecced.getPopularFeedGenerators"
        
        params = {
            'limit': limit
        }
        
        if cursor:
            params['cursor'] = cursor
            
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Error fetching popular feeds: {e}")
            return {}
    
    def get_timeline(self, algorithm: str = "reverse-chronological", cursor: Optional[str] = None, limit: int = 100) -> Dict:
        """Get timeline posts to discover active users."""
        url = f"{self.base_url}/xrpc/app.bsky.feed.getTimeline"
        
        params = {
            'algorithm': algorithm,
            'limit': limit
        }
        
        if cursor:
            params['cursor'] = cursor
            
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Error fetching timeline: {e}")
            return {}
    
    def get_user_profile(self, handle: str) -> Optional[Dict]:
        """Get detailed profile information for a user."""
        url = f"{self.base_url}/xrpc/app.bsky.actor.getProfile"
        
        params = {'actor': handle}
        
        try:
            response = self.session.get(url, params=params)
            response.raise_for_status()
            return response.json()
        except requests.RequestException as e:
            print(f"Error fetching profile for {handle}: {e}")
            return None


def extract_user_data(actor: Dict) -> Dict:
    """Extract relevant user data from actor object."""
    return {
        'handle': actor.get('handle', ''),
        'did': actor.get('did', ''),
        'display_name': actor.get('displayName', ''),
        'followers_count': actor.get('followersCount', 0),
        'following_count': actor.get('followingCount', 0),
        'posts_count': actor.get('postsCount', 0),
        'description': actor.get('description', '').replace('\n', ' ').replace('\r', ' ')
    }


def scrape_top_users(target_count: int, output_file: str, delay: float = 1.0, username: str = None, password: str = None):
    """
    Scrape top users from Bluesky.
    
    Args:
        target_count: Number of users to scrape
        output_file: Output file path
        delay: Delay between API calls in seconds
        username: Bluesky username/email for authentication
        password: Bluesky password for authentication
    """
    
    api = BlueSkyAPI()
    
    # Authenticate if credentials provided
    if username and password:
        if not api.authenticate(username, password):
            print("Authentication failed. Exiting.")
            return
    else:
        print("No credentials provided. Some endpoints may not work.")
        print("To authenticate, use: python script.py -u your_handle -p your_password")
    
    users = []
    cursor = None
    seen_dids = set()
    
    print(f"Starting to scrape top {target_count} Bluesky users...")
    print(f"Output will be saved to: {output_file}")
    
    # Strategy 1: Try search with popular terms
    search_terms = ["", "news", "art", "tech", "crypto", "ai", "music", "sports", "politics"]
    
    for term in search_terms:
        if len(users) >= target_count:
            break
            
        print(f"Searching for users with term: '{term}'...")
        cursor = None
        term_users = 0
        
        while len(users) < target_count and term_users < 500:  # Limit per search term
            data = api.search_users(query=term, cursor=cursor, limit=min(100, target_count - len(users)))
            
            if not data or 'actors' not in data:
                break
                
            actors = data.get('actors', [])
            if not actors:
                break
            
            # Process each actor
            for actor in actors:
                did = actor.get('did', '')
                if did in seen_dids:
                    continue
                seen_dids.add(did)
                
                user_data = extract_user_data(actor)
                users.append(user_data)
                term_users += 1
                
                if len(users) >= target_count:
                    break
            
            cursor = data.get('cursor')
            if not cursor:
                break
                
            time.sleep(delay)
            print(f"  Found {term_users} unique users for term '{term}' (total: {len(users)})")
    
    # Strategy 2: Get users from popular feeds (if authenticated)
    if api.access_token and len(users) < target_count:
        print("Discovering users from popular feeds...")
        feeds_data = api.get_popular_feeds()
        
        if feeds_data and 'feeds' in feeds_data:
            for feed in feeds_data['feeds'][:20]:  # Check top 20 feeds
                creator = feed.get('creator', {})
                did = creator.get('did', '')
                
                if did and did not in seen_dids:
                    seen_dids.add(did)
                    user_data = extract_user_data(creator)
                    users.append(user_data)
                    
                    if len(users) >= target_count:
                        break
                        
                time.sleep(delay * 0.5)
    
    # Strategy 3: Sample from timeline (if authenticated)
    if api.access_token and len(users) < target_count:
        print("Sampling users from timeline...")
        timeline_cursor = None
        timeline_pages = 0
        
        while len(users) < target_count and timeline_pages < 50:
            timeline_data = api.get_timeline(cursor=timeline_cursor, limit=100)
            
            if not timeline_data or 'feed' not in timeline_data:
                break
                
            for post in timeline_data['feed']:
                author = post.get('post', {}).get('author', {})
                did = author.get('did', '')
                
                if did and did not in seen_dids:
                    seen_dids.add(did)
                    user_data = extract_user_data(author)
                    users.append(user_data)
                    
                    if len(users) >= target_count:
                        break
            
            timeline_cursor = timeline_data.get('cursor')
            if not timeline_cursor:
                break
                
            timeline_pages += 1
            time.sleep(delay)
            
            if timeline_pages % 10 == 0:
                print(f"  Processed {timeline_pages} timeline pages (total users: {len(users)})")
    
    print(f"\nTotal unique users found: {len(users)}")
    
    # Sort by follower count (descending)
    users.sort(key=lambda x: x['followers_count'], reverse=True)
    
    # Take only the requested number
    users = users[:target_count]
    
    # Save to file
    save_users_to_file(users, output_file)
    
    print(f"\nCompleted! Scraped {len(users)} users")
    print(f"Data saved to {output_file}")
    
    # Show top 10
    print("\nTop 10 users by follower count:")
    for i, user in enumerate(users[:10], 1):
        print(f"{i:2d}. @{user['handle']} - {user['followers_count']:,} followers")


def save_users_to_file(users: List[Dict], filename: str):
    """Save users data to CSV and TXT files."""
    
    # Save as CSV
    csv_filename = filename.replace('.txt', '.csv') if filename.endswith('.txt') else filename + '.csv'
    
    with open(csv_filename, 'w', newline='', encoding='utf-8') as f:
        fieldnames = ['rank', 'handle', 'did', 'display_name', 'followers_count', 
                     'following_count', 'posts_count', 'description']
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        
        for i, user in enumerate(users, 1):
            user_copy = user.copy()
            user_copy['rank'] = i
            writer.writerow(user_copy)
    
    # Save as TXT (simple format)
    with open(filename, 'w', encoding='utf-8') as f:
        f.write("# Top Bluesky Users by Follower Count\n")
        f.write("# Format: Rank | Handle | DID | Followers | Display Name\n\n")
        
        for i, user in enumerate(users, 1):
            f.write(f"{i:4d} | @{user['handle']} | {user['did']} | {user['followers_count']:,} | {user['display_name']}\n")


def main():
    parser = argparse.ArgumentParser(description='Download top Bluesky users by follower count')
    parser.add_argument('-n', '--number', type=int, default=1000,
                       help='Number of top users to download (default: 1000)')
    parser.add_argument('-o', '--output', type=str, default='bluesky_top_users.txt',
                       help='Output filename (default: bluesky_top_users.txt)')
    parser.add_argument('-d', '--delay', type=float, default=1.0,
                       help='Delay between API calls in seconds (default: 1.0)')
    parser.add_argument('-u', '--username', type=str,
                       help='Bluesky username/handle for authentication (e.g., yourname.bsky.social)')
    parser.add_argument('-p', '--password', type=str,
                       help='Bluesky password for authentication')
    
    args = parser.parse_args()
    
    if args.number <= 0:
        print("Error: Number of users must be positive")
        return
    
    if args.number > 100000:
        print(f"Warning: Requesting {args.number} users may take a very long time")
        response = input("Continue? (y/N): ")
        if response.lower() != 'y':
            return
    
    # Get credentials if not provided via command line
    username = args.username
    password = args.password
    
    if not username:
        print("\nBluesky authentication required for full functionality.")
        print("You can:")
        print("1. Provide credentials now")
        print("2. Run without auth (limited results)")
        choice = input("\nEnter 1 or 2: ").strip()
        
        if choice == "1":
            username = input("Bluesky username/handle: ").strip()
            import getpass
            password = getpass.getpass("Bluesky password: ")
    
    try:
        scrape_top_users(args.number, args.output, args.delay, username, password)
    except KeyboardInterrupt:
        print("\nScript interrupted by user")
    except Exception as e:
        print(f"An error occurred: {e}")


if __name__ == "__main__":
    main()
    