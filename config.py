"""
Configuration management for the Bluesky feed generator
"""
from dataclasses import dataclass
from typing import List, Optional
import os
# from dotenv import load_dotenv

# load_dotenv()

@dataclass
class JetStreamConfig:
    """JetStream connection configuration"""
    url: str = "wss://jetstream2.us-east.bsky.network/subscribe"
    compress: bool = True  # Enable compression for ~50% bandwidth savings
    wanted_collections: List[str] = None
    wanted_dids: List[str] = None
    max_message_size_bytes: int = 1048576  # 1MB default
    
    def __post_init__(self):
        if self.wanted_collections is None:
            self.wanted_collections = ["app.bsky.feed.post", "app.bsky.feed.like"]

@dataclass
class NLPConfig:
    """NLP processing configuration"""
    enable_sentiment: bool = True
    enable_haiku_detection: bool = True
    enable_semantic_matching: bool = True
    enable_transformer_sentiment: bool = True # os.getenv("ENABLE_TRANSFORMER_SENTIMENT", "true").lower() == "true"
    enable_sentence_transformers: bool = True # os.getenv("ENABLE_SENTENCE_TRANSFORMERS", "true").lower() == "true"
    sentiment_model: str = "cardiffnlp/twitter-roberta-base-sentiment"
    semantic_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    min_confidence: float = 0.7
    max_text_length: int = 512

@dataclass
class ProcessingConfig:
    """Post processing configuration"""
    worker_threads: int = int(os.getenv("WORKER_THREADS", "8"))
    max_queue_size: int = int(os.getenv("MAX_QUEUE_SIZE", "100000"))
    skip_replies: bool = os.getenv("SKIP_REPLIES", "true").lower() == "true"
    scoreboard_retention_seconds: int  # Set via command line argument, no default here
    scoreboard_cleanup_interval: int = 1  # Cleanup interval for testing (should match or be faster than retention)

@dataclass
class ProfilerConfig:
    """Profiler configuration"""
    enabled: bool = True #os.getenv("PROFILER_ENABLED", "true").lower() == "true"
    worker_threads: int = int(os.getenv("PROFILER_WORKER_THREADS", "2"))  # Reduced back to 2 for better rate limiting
    max_queue_size: int = int(os.getenv("PROFILER_MAX_QUEUE_SIZE", "10000"))
    cache_ttl_seconds: int = int(os.getenv("PROFILER_CACHE_TTL", str(168 * 3600)))  # 168 hours = 7 days
    api_delay: float = float(os.getenv("PROFILER_API_DELAY", "0.05"))  # Reduced from 0.2s to 0.05s for testing
    max_retries: int = int(os.getenv("PROFILER_MAX_RETRIES", "2"))  # Reduced retries
    initial_backoff: float = float(os.getenv("PROFILER_INITIAL_BACKOFF", "0.5"))  # Reduced backoff
    max_backoff: float = float(os.getenv("PROFILER_MAX_BACKOFF", "10.0"))  # Reduced max backoff
    fetch_posts: bool = os.getenv("PROFILER_FETCH_POSTS", "true").lower() == "true"  # Enabled by default
    cache_only_mode: bool = os.getenv("PROFILER_CACHE_ONLY", "false").lower() == "true"  # Disable cache-only mode to get real profiles

@dataclass
class FeedConfig:
    """Feed generation configuration"""
    redis_url: str = os.getenv("REDIS_URL", "redis://localhost:6379")
    database_url: str = os.getenv("DATABASE_URL", "postgresql://localhost/bluesky_feeds")
    max_feed_size: int = 100
    cache_ttl: int = 3600  # 1 hour
    cleanup_interval: int = 10 #300  # 5 minutes 
    #TODO Check this. It is actually used by accident in scoreboard where it has a different meanning!!! This is very confusing
    # since the scoreboard should be cleanued up faster than retention_interval.

@dataclass    
class TraceDataConfig:
    """Trace data logging configuration"""
    trace_enabled: bool = os.getenv("TRACE_ENABLED", "true").lower() == "true"
    trace_max_file_size_mb: int = int(os.getenv("TRACE_MAX_FILE_SIZE_MB", "100"))
    trace_max_files_to_keep: int = int(os.getenv("TRACE_MAX_FILES_TO_KEEP", "10"))
    trace_output_dir: str = os.getenv("TRACE_OUTPUT_DIR", "trace_data")
    
@dataclass
class APIConfig:
    """API server configuration"""
    host: str = os.getenv("API_HOST", "0.0.0.0")
    port: int = int(os.getenv("API_PORT", "8080"))
    metrics_port: int = int(os.getenv("METRICS_PORT", "9090"))
    # Bluesky feed generator configuration
    service_did: str = os.getenv("SERVICE_DID", "")  # Will be set to did:web:hostname if not provided
    publisher_did: str = os.getenv("PUBLISHER_DID", "did:plc:vao23dmph7uezdt3gzk7nxwm")  # DID of the account that will publish the feeds

class Config:
    """Main configuration container"""
    def __init__(self):
        self.jetstream = JetStreamConfig()
        self.nlp = NLPConfig()
        self.processing = ProcessingConfig()
        self.profiler = ProfilerConfig()
        self.feed = FeedConfig()
        self.api = APIConfig()
        self.trace_data = TraceDataConfig()
        
        # Bluesky credentials for feed publishing
        self.bluesky_handle = os.getenv("BLUESKY_HANDLE")
        self.bluesky_password = os.getenv("BLUESKY_PASSWORD")
        self.hostname = os.getenv("HOSTNAME", "bsky-testing.dfeldman.org")
        
        # Set service DID if not provided
        if not self.api.service_did:
            self.api.service_did = f"did:web:{self.hostname}"
        
        # Set publisher DID if not provided 
        # Publisher DID should be your actual Bluesky account DID, not the service DID
        if not self.api.publisher_did:
            # Try to get from environment, otherwise default to service DID
            self.api.publisher_did = os.getenv("PUBLISHER_DID", self.api.service_did)
        
        # Debugging
        self.debug = True # os.getenv("DEBUG", "false").lower() == "true"
