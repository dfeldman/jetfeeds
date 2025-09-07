"""
Trace Data Module - Stores detailed post processing information in JSON Lines format
"""
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, Optional
from dataclasses import dataclass, asdict
import os

logger = logging.getLogger(__name__)

@dataclass
class PostTrace:
    """Container for all post trace data"""
    # Core identifiers
    cid: str
    uri: str
    author_did: str
    
    # Post content
    text: str
    created_at: str
    indexed_at: str
    
    # Processing metadata
    processed_at: str
    time_us: int
    
    # Reply structure
    reply_parent: Optional[str] = None
    reply_root: Optional[str] = None
    
    # Engagement metrics
    like_count: int = 0
    
    # Profile data (if available)
    profile: Optional[Dict[str, Any]] = None
    
    # NLP results (if available)
    nlp_sentiment: Optional[Dict[str, Any]] = None
    nlp_language: Optional[str] = None
    nlp_is_haiku: Optional[bool] = None
    nlp_haiku_lines: Optional[list] = None
    nlp_semantic_similarity: Optional[float] = None
    nlp_entities: Optional[list] = None
    nlp_category_similarities: Optional[Dict[str, float]] = None
    
    # Feed processing results
    feeds_added_to: int = 0
    feed_scores: Optional[Dict[str, float]] = None
    
    # Raw message data (truncated for size)
    raw_commit: Optional[Dict[str, Any]] = None

class TraceDataLogger:
    """
    Logs detailed post processing data to JSON Lines files
    """
    
    def __init__(self, config=None, output_dir: str = "trace_data"):
        self.config = config
        
        # Handle both dict and dataclass configs
        if hasattr(config, '__dict__'):
            # It's a dataclass, convert to dict for easier access
            config_dict = config.__dict__
        elif isinstance(config, dict):
            config_dict = config
        else:
            config_dict = {}
        
        # Set output directory from config or parameter
        if hasattr(config, 'trace_output_dir'):
            self.output_dir = Path(config.trace_output_dir)
        elif 'trace_output_dir' in config_dict:
            self.output_dir = Path(config_dict['trace_output_dir'])
        else:
            self.output_dir = Path(output_dir)
        
        self.output_dir.mkdir(exist_ok=True)
        
        # Current file info
        self.current_file = None
        self.current_file_path = None
        self.file_lock = threading.Lock()
        
        # Configuration with proper defaults
        if hasattr(config, 'trace_enabled'):
            self.enabled = config.trace_enabled
        else:
            self.enabled = config_dict.get('trace_enabled', True)
            
        if hasattr(config, 'trace_max_file_size_mb'):
            self.max_file_size_mb = config.trace_max_file_size_mb
        else:
            self.max_file_size_mb = config_dict.get('trace_max_file_size_mb', 100)
            
        if hasattr(config, 'trace_max_files_to_keep'):
            self.max_files_to_keep = config.trace_max_files_to_keep
        else:
            self.max_files_to_keep = config_dict.get('trace_max_files_to_keep', 10)
        
        # Statistics
        self.posts_logged = 0
        self.files_created = 0
        self.bytes_written = 0
        
        if self.enabled:
            self._create_new_file()
            logger.info(f"TraceDataLogger initialized, writing to: {self.current_file_path}")
        else:
            logger.info("TraceDataLogger disabled by configuration")
    
    def _create_new_file(self):
        """Create a new JSON Lines file with timestamp"""
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        filename = f"post_trace_{timestamp}.jsonl"
        self.current_file_path = self.output_dir / filename
        
        with self.file_lock:
            if self.current_file:
                self.current_file.close()
            
            self.current_file = open(self.current_file_path, 'w', encoding='utf-8')
            self.files_created += 1
            
            # Write header comment (as a JSON object for consistency)
            header = {
                "_meta": {
                    "file_type": "bluesky_post_trace",
                    "created_at": datetime.now(timezone.utc).isoformat(),
                    "description": "Detailed post processing trace data in JSON Lines format"
                }
            }
            self.current_file.write(json.dumps(header, ensure_ascii=False) + '\n')
            self.current_file.flush()
        
        # Clean up old files
        self._cleanup_old_files()
        
        logger.info(f"Created new trace file: {filename}")
    
    def _cleanup_old_files(self):
        """Remove old trace files to keep disk usage manageable"""
        try:
            trace_files = list(self.output_dir.glob("post_trace_*.jsonl"))
            trace_files.sort(key=lambda f: f.stat().st_mtime)
            
            while len(trace_files) > self.max_files_to_keep:
                old_file = trace_files.pop(0)
                old_file.unlink()
                logger.info(f"Removed old trace file: {old_file.name}")
        except Exception as e:
            logger.error(f"Error cleaning up old trace files: {e}")
    
    def _should_rotate_file(self) -> bool:
        """Check if current file should be rotated"""
        if not self.current_file_path or not self.current_file_path.exists():
            return True
        
        size_mb = self.current_file_path.stat().st_size / (1024 * 1024)
        return size_mb >= self.max_file_size_mb
    
    def log_post(self, post_data: Dict[str, Any], nlp_result: Any = None, feeds_added: int = 0, feed_scores: Dict[str, float] = None):
        """
        Log detailed post trace data
        
        Args:
            post_data: The post data dictionary
            nlp_result: NLP analysis results
            feeds_added: Number of feeds this post was added to
            feed_scores: Dictionary of feed_id -> score mappings
        """
        if not self.enabled:
            return
        
        try:
            # Check if we need to rotate the file
            if self._should_rotate_file():
                self._create_new_file()
            
            # Extract post information
            post = post_data.get('post', {})
            message = post_data.get('message', {})
            commit = message.get('commit', {}) if message else {}
            record = commit.get('record', {})
            
            # Create trace object
            trace = PostTrace(
                # Core identifiers
                cid=post.get('cid', commit.get('cid', '')),
                uri=post.get('uri', commit.get('uri', '')),
                author_did=post.get('author_did', message.get('did', '')),
                
                # Post content
                text=post.get('text', record.get('text', '')),
                created_at=post.get('created_at', record.get('createdAt', '')),
                indexed_at=post.get('indexed_at', ''),
                
                # Processing metadata
                processed_at=datetime.now(timezone.utc).isoformat(),
                time_us=message.get('time_us', 0),
                
                # Reply structure
                reply_parent=post.get('reply_parent'),
                reply_root=post.get('reply_root'),
                
                # Engagement metrics
                like_count=post_data.get('like_count', 0),
                
                # Profile data
                profile=post_data.get('profile'),
                
                # Feed processing results
                feeds_added_to=feeds_added,
                feed_scores=feed_scores,
                
                # Raw commit (limited to avoid huge files)
                raw_commit=self._sanitize_commit(commit)
            )
            
            # Add NLP results if available
            if nlp_result:
                if hasattr(nlp_result, 'sentiment') and nlp_result.sentiment:
                    trace.nlp_sentiment = nlp_result.sentiment
                if hasattr(nlp_result, 'language'):
                    trace.nlp_language = nlp_result.language
                if hasattr(nlp_result, 'is_haiku'):
                    trace.nlp_is_haiku = nlp_result.is_haiku
                if hasattr(nlp_result, 'haiku_lines'):
                    trace.nlp_haiku_lines = nlp_result.haiku_lines
                if hasattr(nlp_result, 'semantic_similarity'):
                    trace.nlp_semantic_similarity = nlp_result.semantic_similarity
                if hasattr(nlp_result, 'entities'):
                    trace.nlp_entities = nlp_result.entities
                if hasattr(nlp_result, 'category_similarities'):
                    trace.nlp_category_similarities = nlp_result.category_similarities
            
            # Convert to dict and write to file
            trace_dict = asdict(trace)
            
            with self.file_lock:
                if self.current_file:
                    json_line = json.dumps(trace_dict, ensure_ascii=False, default=str)
                    self.current_file.write(json_line + '\n')
                    self.current_file.flush()
                    
                    self.posts_logged += 1
                    self.bytes_written += len(json_line.encode('utf-8'))
        
        except Exception as e:
            logger.error(f"Error logging post trace data: {e}", exc_info=True)
    
    def _sanitize_commit(self, commit: Dict[str, Any]) -> Dict[str, Any]:
        """Sanitize commit data to avoid overly large traces"""
        if not commit:
            return None
        
        # Keep only essential fields
        sanitized = {
            'uri': commit.get('uri'),
            'cid': commit.get('cid'),
            'collection': commit.get('collection'),
            'operation': commit.get('operation')
        }
        
        # Include record but limit size
        record = commit.get('record', {})
        if record:
            sanitized['record'] = {
                'text': record.get('text', '')[:1000],  # Limit text length
                'createdAt': record.get('createdAt'),
                'reply': record.get('reply'),
                '$type': record.get('$type')
            }
        
        return sanitized
    
    def get_stats(self) -> Dict[str, Any]:
        """Get statistics about trace logging"""
        return {
            'enabled': self.enabled,
            'posts_logged': self.posts_logged,
            'files_created': self.files_created,
            'bytes_written': self.bytes_written,
            'current_file': str(self.current_file_path) if self.current_file_path else None,
            'output_dir': str(self.output_dir)
        }
    
    def close(self):
        """Close the current trace file"""
        with self.file_lock:
            if self.current_file:
                self.current_file.close()
                self.current_file = None
        logger.info("TraceDataLogger closed")
    
    def __del__(self):
        """Ensure file is closed on deletion"""
        try:
            self.close()
        except:
            pass

# Global instance for easy access
_trace_logger = None
_trace_logger_lock = threading.Lock()

def get_trace_logger(config=None):
    """Get singleton trace logger instance"""
    global _trace_logger
    
    if _trace_logger is None:
        with _trace_logger_lock:
            if _trace_logger is None:
                _trace_logger = TraceDataLogger(config)
    
    return _trace_logger

def reset_trace_logger():
    """Reset the singleton (mainly for testing)"""
    global _trace_logger
    with _trace_logger_lock:
        if _trace_logger:
            _trace_logger.close()
        _trace_logger = None
