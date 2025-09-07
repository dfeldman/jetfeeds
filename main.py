"""
Database-enabled feed server with cursor pagination
"""
import asyncio
import sys
import signal
import threading
import logging
import argparse
from aiohttp import web

from config import Config
from feed_engine import FeedEngine
from database_feed_api import create_database_feed_api

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Global variables
feed_engine = None
shutdown_event = threading.Event()
feed_thread = None

def signal_handler(signum, frame):
    """Handle shutdown signals"""
    logger.info(f"Received signal {signum}, shutting down...")
    shutdown_event.set()
    
    # Wait for feed engine to shut down gracefully
    global feed_thread
    if feed_thread and feed_thread.is_alive():
        logger.info("Waiting for feed engine to shut down...")
        feed_thread.join(timeout=10)  # Wait up to 10 seconds
        if feed_thread.is_alive():
            logger.warning("Feed engine did not shut down gracefully")
    
    sys.exit(0)

async def init_database():
    """Initialize database tables"""
    try:
        from database import init_database
        init_database()
        logger.info("Database initialized successfully")
    except ImportError:
        logger.warning("Database modules not available, running without database persistence")
    except Exception as e:
        logger.error(f"Error initializing database: {e}")
        raise

def start_feed_engine(config):
    """Start the feed engine in a separate thread"""
    global feed_engine, feed_thread
    
    logger.info("Starting feed engine in database mode...")
    
    feed_engine = FeedEngine(shutdown_event=shutdown_event, config=config)
    
    # Enable database persistence for feeds that support it
    for feed in feed_engine.feeds:
        if hasattr(feed, 'enable_database_storage'):
            feed.enable_database_storage()
        elif hasattr(feed, 'use_database'):
            feed.use_database = True
    
    logger.info(f"Enabled database storage for {len(feed_engine.feeds)} feeds")
    
    # Run feed engine in a separate thread
    def run_engine():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            loop.run_until_complete(feed_engine.run())
        except Exception as e:
            logger.error(f"Feed engine error: {e}")
        finally:
            loop.close()
    
    feed_thread = threading.Thread(target=run_engine, daemon=False)
    feed_thread.start()
    logger.info("Feed engine started in background thread")

async def create_app(config):
    """Create and configure the web application"""
    # Set environment variable to enable database for all feeds BEFORE creating FeedEngine
    import os
    os.environ['USE_DATABASE_FEEDS'] = 'true'
    
    # Initialize database
    await init_database()
    
    # Start feed engine
    start_feed_engine(config)
    
    # Wait a moment for feed engine to initialize
    await asyncio.sleep(1)
    
    # Create database-enabled API
    api = create_database_feed_api(feed_engine, config)
    
    return api.app

async def main():
    """Main entry point"""
    # Parse command line arguments
    parser = argparse.ArgumentParser(description='Bluesky Feed Generator')
    parser.add_argument('--retention-seconds', type=int, default=300,
                       help='Scoreboard retention time in seconds (default: 300, use 1 for debugging) - SINGLE SOURCE OF TRUTH')
    
    args = parser.parse_args()
    
    # Setup signal handlers
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    config = Config()
    # Set retention from command line argument (single source of truth)
    config.processing.scoreboard_retention_seconds = args.retention_seconds
    
    logger.info("Starting Database-Enabled Bluesky Feed Generator")
    logger.info(f"API will be available at http://{config.api.host}:{config.api.port}")
    logger.info(f"Scoreboard retention: {args.retention_seconds} seconds")
    
    # Create application
    app = await create_app(config)
    
    # Create and start web server
    runner = web.AppRunner(app)
    await runner.setup()
    
    site = web.TCPSite(runner, config.api.host, config.api.port)
    await site.start()
    
    logger.info(f"Server started on http://{config.api.host}:{config.api.port}")
    logger.info("Available endpoints:")
    logger.info("  GET /.well-known/did.json - DID document")
    logger.info("  GET /xrpc/app.bsky.feed.describeFeedGenerator - Feed descriptions")
    logger.info("  GET /xrpc/app.bsky.feed.getFeedSkeleton - Feed with cursor pagination")
    logger.info("  GET /feeds - List all feeds")
    logger.info("  GET /feeds/{feed_id} - Get feed metadata")
    logger.info("  GET /feeds/{feed_id}/posts - Get feed posts with cursor pagination")
    logger.info("  GET /stats - Engine statistics")
    logger.info("  GET /health - Health check")
    
    try:
        # Keep the server running
        while not shutdown_event.is_set():
            await asyncio.sleep(1)
    except KeyboardInterrupt:
        logger.info("Received keyboard interrupt")
    finally:
        logger.info("Shutting down server...")
        await runner.cleanup()

if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Server stopped")
    except Exception as e:
        logger.error(f"Server error: {e}")
        sys.exit(1)
