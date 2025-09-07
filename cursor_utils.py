"""
Cursor utilities for pagination
"""
import base64
import json
from typing import Optional, Dict, Any
from datetime import datetime


def encode_cursor(data: Dict[str, Any]) -> str:
    """Encode cursor data to base64 string"""
    json_str = json.dumps(data, default=str)
    return base64.b64encode(json_str.encode()).decode()


def decode_cursor(cursor_str: str) -> Optional[Dict[str, Any]]:
    """Decode cursor string to data dict"""
    try:
        json_str = base64.b64decode(cursor_str.encode()).decode()
        return json.loads(json_str)
    except Exception:
        return None


def create_feed_cursor(post_id: int, indexed_at: datetime, score: float, user_id: Optional[str] = None, cid: Optional[str] = None) -> str:
    """Create a cursor for feed pagination
    
    Creates a compound cursor following Bluesky's recommendation of timestamp::cid format
    Falls back to base64 JSON for complex cursors with scores
    """
    if cid and not user_id and score == 0:
        # Simple timestamp::cid format (recommended by Bluesky)
        timestamp_ms = int(indexed_at.timestamp() * 1000)
        return f"{timestamp_ms}::{cid}"
    else:
        # Complex cursor with additional data - use base64 JSON
        cursor_data = {
            'post_id': post_id,
            'indexed_at': indexed_at.isoformat(),
            'score': score
        }
        if user_id:
            cursor_data['user_id'] = user_id
        if cid:
            cursor_data['cid'] = cid
        
        return encode_cursor(cursor_data)


def create_user_feed_cursor(post_id: int, indexed_at: datetime, score: float, user_id: str, cid: Optional[str] = None) -> str:
    """Create a user-specific cursor for feed pagination"""
    return create_feed_cursor(post_id, indexed_at, score, user_id, cid)


def parse_feed_cursor(cursor_str: str) -> Optional[Dict[str, Any]]:
    """Parse a feed cursor
    
    Handles both simple timestamp::cid format and complex base64 JSON format
    """
    if not cursor_str:
        return None
    
    # Try to parse as simple timestamp::cid format first
    if '::' in cursor_str and not cursor_str.startswith('ey'):  # base64 typically starts with 'ey'
        try:
            parts = cursor_str.split('::', 1)
            if len(parts) == 2:
                timestamp_ms = int(parts[0])
                cid = parts[1]
                indexed_at = datetime.fromtimestamp(timestamp_ms / 1000)
                return {
                    'indexed_at': indexed_at,
                    'cid': cid,
                    'post_id': None,  # Not available in simple format
                    'score': 0
                }
        except (ValueError, IndexError):
            pass
    
    # Fall back to base64 JSON format
    data = decode_cursor(cursor_str)
    if not data:
        return None
    
    try:
        # Convert indexed_at back to datetime
        if 'indexed_at' in data:
            data['indexed_at'] = datetime.fromisoformat(data['indexed_at'])
        return data
    except Exception:
        return None
