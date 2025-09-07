"""
Prefilter module for filtering low-quality posts before they reach the scoreboard
"""
import logging
import re
from typing import Dict, Optional

logger = logging.getLogger(__name__)

class Prefilter:
    """
    Prefilter component that filters out low-quality posts before they reach the scoreboard.
    This will become more sophisticated over time.
    """
    
    def __init__(self, config=None):
        self.config = config or {}
        self.prefiltered_count = 0
        
        # Configuration options
        self.skip_replies = self.config.get('skip_replies', True)
        self.min_text_length = self.config.get('min_text_length', 10)
        self.min_word_count = self.config.get('min_word_count', 6)
        self.max_hashtags = self.config.get('max_hashtags', 1)
        self.allow_mentions = self.config.get('allow_mentions', False)
        
        logger.info(f"Prefilter initialized with skip_replies={self.skip_replies}, "
                   f"min_text_length={self.min_text_length}, min_word_count={self.min_word_count}")
    
    def should_filter_message(self, message) -> bool:
        """
        Check if a message should be filtered out before reaching the scoreboard.
        Returns True if the message should be filtered (dropped), False if it should pass through.
        """
        try:
            # Only process commits with posts
            if message.kind != 'commit' or not message.commit:
                return True
            
            if message.commit.get('collection') not in ['app.bsky.feed.post', 'app.bsky.feed.like']:
                return True
            
            # Let likes through for scoreboard processing
            if message.commit.get('collection') == 'app.bsky.feed.like':
                return False
            
            # For posts, apply quality filters
            record = message.commit.get('record', {})
            text = record.get('text', '')
            
            # Skip very short posts
            if not text or len(text.strip()) < self.min_text_length:
                self.prefiltered_count += 1
                return True
            
            # Skip reply posts (if configured)
            if self.skip_replies and self._is_reply_post(record):
                self.prefiltered_count += 1
                return True
            
            # Apply low-quality post filters
            if self._is_low_quality_post(text):
                self.prefiltered_count += 1
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error in prefilter: {e}", exc_info=True)
            # On error, let the message through rather than risk dropping valid content
            return False
    
    def _is_reply_post(self, record: Dict) -> bool:
        """Check if a post is a reply to another post"""
        return 'reply' in record and record['reply'] is not None
    
    def _is_low_quality_post(self, text: str) -> bool:
        """Check if a post is low quality based on various indicators"""
        # Count hashtags
        hashtag_count = text.count('#')
        if hashtag_count > self.max_hashtags:
            return True
        
        # Check for @ symbols (mentions) if not allowed
        if not self.allow_mentions and '@' in text:
            return True
        
        # Check for URL shorteners and common spam domains
        url_shorteners = [
            'bit.ly', 'tinyurl.com', 'short.link', 't.co', 'goo.gl', 
            'ow.ly', 'buff.ly', 'is.gd', 'tiny.cc', 'rebrand.ly',
            'cutt.ly', 'short.gy', 'shor.by', 'clc.to', 'amzn.co'
        ]
        
        text_lower = text.lower()
        for shortener in url_shorteners:
            if shortener in text_lower:
                return True
        
        # Check for advertising/promotional content
        if self._contains_advertising_content(text):
            return True
        
        # Check word count
        words = text.split()
        if len(words) < self.min_word_count:
            return True
        
        return False
    
    def _contains_advertising_content(self, text: str) -> bool:
        """Check if text contains advertising or promotional content"""
        text_lower = text.lower()
        
        # Check for advertising/promotional words
        ad_words = ['ad', 'promo', 'deal']
        for word in ad_words:
            # Check for standalone words (word boundaries)
            if re.search(r'\b' + re.escape(word) + r'\b', text_lower):
                return True
            # Check for hashtag versions
            if f'#{word}' in text_lower:
                return True
        
        # Check for advertising symbols
        ad_symbols = ['®', '%']
        for symbol in ad_symbols:
            if symbol in text:
                return True
        
        return False
    
    def get_stats(self) -> Dict:
        """Get prefilter statistics"""
        return {
            'prefiltered_count': self.prefiltered_count
        }
