#!/usr/bin/env python3
"""
Show profile cache status
"""
import sys
import os

# Add the parent directory to the path to import modules
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database import ProfileCache, db
import logging
from datetime import datetime, timedelta

# Set up logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def show_profile_cache_status():
    """Show detailed profile cache statistics"""
    
    try:
        if db.is_closed():
            db.connect()
            
        total_profiles = ProfileCache.select().count()
        
        if total_profiles == 0:
            print("📋 Profile Cache Status: Empty")
            return
        
        # Count by account status
        suspended_count = ProfileCache.select().where(ProfileCache.account_suspended == True).count()
        active_count = ProfileCache.select().where(ProfileCache.account_suspended == False).count()
        
        # Count by age (last 24 hours, last week, older)
        now = datetime.utcnow()
        last_24h = now - timedelta(hours=24)
        last_week = now - timedelta(days=7)
        
        recent_count = ProfileCache.select().where(ProfileCache.cached_at >= last_24h).count()
        week_count = ProfileCache.select().where(ProfileCache.cached_at >= last_week).count() - recent_count
        older_count = total_profiles - week_count - recent_count
        
        print("📋 Profile Cache Status")
        print("=" * 40)
        print(f"Total cached profiles: {total_profiles:,}")
        print()
        print("By Account Status:")
        print(f"  ✅ Active accounts: {active_count:,}")
        print(f"  🚫 Suspended accounts: {suspended_count:,}")
        print()
        print("By Cache Age:")
        print(f"  🕐 Last 24 hours: {recent_count:,}")
        print(f"  📅 Last week: {week_count:,}")
        print(f"  📁 Older: {older_count:,}")
        
        # Show some example suspended accounts
        if suspended_count > 0:
            print(f"\nExample suspended accounts:")
            suspended_examples = (ProfileCache.select()
                                .where(ProfileCache.account_suspended == True)
                                .limit(5))
            for profile in suspended_examples:
                print(f"  - {profile.did} (@{profile.handle})")
        
    except Exception as e:
        logger.error(f"Error checking profile cache: {e}")
        
    finally:
        if not db.is_closed():
            db.close()

if __name__ == "__main__":
    show_profile_cache_status()
