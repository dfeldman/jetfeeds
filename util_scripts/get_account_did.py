#!/usr/bin/env python3
"""
Get your Bluesky account DID from your handle
"""
import asyncio
import os
import requests
import sys

def get_did_from_handle(handle):
    """Get DID from Bluesky handle"""
    try:
        # Remove @ if present
        if handle.startswith('@'):
            handle = handle[1:]
        
        # Query AT Protocol to resolve handle to DID
        url = f"https://bsky.social/xrpc/com.atproto.identity.resolveHandle"
        params = {'handle': handle}
        
        response = requests.get(url, params=params)
        response.raise_for_status()
        
        data = response.json()
        return data.get('did')
        
    except Exception as e:
        print(f"Error resolving handle {handle}: {e}")
        return None

def main():
    """Main function"""
    # Get handle from environment or prompt
    handle = os.getenv("BLUESKY_HANDLE")
    
    if not handle:
        handle = input("Enter your Bluesky handle (e.g., username.bsky.social): ").strip()
    
    if not handle:
        print("No handle provided")
        sys.exit(1)
    
    print(f"Looking up DID for handle: {handle}")
    
    did = get_did_from_handle(handle)
    
    if did:
        print(f"\n✓ Your account DID: {did}")
        print(f"\nTo use this in your feed generator, set:")
        print(f"export PUBLISHER_DID='{did}'")
        print(f"\nOr add to your .env file:")
        print(f"PUBLISHER_DID={did}")
        print(f"\nThis will make your feed URIs use your account DID:")
        print(f"at://{did}/app.bsky.feed.generator/feed-name")
    else:
        print("✗ Could not resolve handle to DID")
        sys.exit(1)

if __name__ == "__main__":
    main()
