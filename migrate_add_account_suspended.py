#!/usr/bin/env python3
"""
Migration script to add account_suspended column to ProfileCache table
"""
import sys
import logging

# Add the project directory to the Python path
sys.path.insert(0, '/Users/dfeldman/work/dfeldman/bluesky_feedgen')

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

def migrate_database():
    """Add account_suspended column to ProfileCache table if it doesn't exist"""
    try:
        from database import db, ProfileCache
        
        # Connect to database if needed
        if db.is_closed():
            db.connect()
        
        # Check if the column already exists
        cursor = db.cursor()
        
        # Check column existence
        cursor.execute("""
            SELECT column_name 
            FROM information_schema.columns 
            WHERE table_name='profilecache' AND column_name='account_suspended'
        """)
        
        if cursor.fetchone():
            logger.info("✅ Column 'account_suspended' already exists in ProfileCache table")
            return True
        
        # Add the column
        logger.info("📝 Adding 'account_suspended' column to ProfileCache table...")
        cursor.execute("""
            ALTER TABLE profilecache 
            ADD COLUMN account_suspended BOOLEAN DEFAULT FALSE
        """)
        
        logger.info("✅ Successfully added 'account_suspended' column to ProfileCache table")
        return True
        
    except Exception as e:
        logger.error(f"❌ Migration failed: {e}")
        return False
    finally:
        if not db.is_closed():
            db.close()

if __name__ == "__main__":
    success = migrate_database()
    if success:
        print("\n🎉 Database migration completed successfully!")
    else:
        print("\n💥 Database migration failed!")
        sys.exit(1)
