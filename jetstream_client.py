"""
JetStream WebSocket client with compression support
"""
import asyncio
import json
try:
    import zstandard as zstd
    ZSTD_AVAILABLE = True
except ImportError:
    ZSTD_AVAILABLE = False
    print("Warning: zstandard not available, compression disabled")

from typing import AsyncGenerator, Dict, Optional, List, Any
try:
    import websocket
    WEBSOCKET_AVAILABLE = True
except ImportError:
    WEBSOCKET_AVAILABLE = False
    print("Warning: websocket-client not available")

import ssl
from dataclasses import dataclass
try:
    import structlog
    logger = structlog.get_logger()
except ImportError:
    import logging
    logger = logging.getLogger(__name__)
    
import time
from urllib.parse import urlencode

@dataclass
class JetStreamMessage:
    """Parsed JetStream message"""
    did: str
    time_us: int
    kind: str
    commit: Optional[Dict] = None
    identity: Optional[Dict] = None
    account: Optional[Dict] = None

class JetStreamClient:
    """
    Async JetStream client with compression and filtering
    """
    
    def __init__(self, config):
        self.config = config
        self.ws = None
        self.decompressor = None
        self.running = False
        self.reconnect_delay = 5
        self.max_reconnect_delay = 60
        
        if config.compress:
            self._init_decompressor()
    
    def _init_decompressor(self):
        """Initialize zstd decompressor with JetStream dictionary"""
        if True or not ZSTD_AVAILABLE: # TODO compression disabled temprarily because it isn't working
            logger.warning("zstd not available, compression disabled")
            self.config.compress = False
            return
            
        try:
            # Try to load dictionary file if available
            with open('zstd_dictionary', 'rb') as f:
                dictionary = f.read()
            dctx = zstd.ZstdDecompressor(dict_data=zstd.ZstdCompressionDict(dictionary))
            self.decompressor = dctx
            logger.info("zstd decompressor initialized with dictionary")
        except FileNotFoundError:
            logger.warning("zstd dictionary not found, using default decompressor")
            # Fall back to default decompressor
            self.decompressor = zstd.ZstdDecompressor()
        except Exception as e:
            logger.error(f"Failed to initialize decompressor: {e}")
            self.config.compress = False
    
    def _build_url(self) -> str:
        """Build WebSocket URL with query parameters"""
        url = self.config.url
        params = {}
        
        if self.config.compress:
            params["compress"] = "true"
        
        if self.config.wanted_dids:
            params["wantedDids"] = ",".join(self.config.wanted_dids)
        
        if self.config.max_message_size_bytes:
            params["maxMessageSizeBytes"] = str(self.config.max_message_size_bytes)
        
        # Build base URL with standard parameters
        if params:
            url += "?" + urlencode(params)
        
        # Add multiple wantedCollections parameters manually
        if self.config.wanted_collections:
            separator = "&" if "?" in url else "?"
            collection_params = []
            for collection in self.config.wanted_collections:
                collection_params.append(f"wantedCollections={collection}")
            url += separator + "&".join(collection_params)
        
        return url
    
    async def connect(self):
        """Establish WebSocket connection"""
        url = self._build_url()
        logger.info(f"Connecting to JetStream: {url}")
        
        try:
            self.ws = websocket.create_connection(
                url,
                sslopt={"cert_reqs": ssl.CERT_NONE},
                timeout=30
            )
            logger.info("Connected to JetStream")
            self.reconnect_delay = 5  # Reset reconnect delay on successful connection
        except Exception as e:
            logger.error(f"Failed to connect to JetStream: {e}")
            raise
    
    def _parse_message(self, raw_data: Any) -> Optional[JetStreamMessage]:
        """Parse raw message into JetStreamMessage"""
        try:
            # Decompress if needed
            if self.config.compress and self.decompressor and isinstance(raw_data, bytes) and ZSTD_AVAILABLE:
                try:
                    raw_data = self.decompressor.decompress(raw_data)
                except Exception as e:
                    logger.debug(f"Decompression failed, skipping message: {e}")
                    return None
            
            # Parse JSON
            if isinstance(raw_data, bytes):
                try:
                    data = json.loads(raw_data.decode('utf-8'))
                except UnicodeDecodeError as e:
                    # This happens when we receive compressed data but compression is misconfigured
                    logger.debug(f"UTF-8 decode failed, likely compressed data: {e}")
                    return None
            else:
                data = json.loads(raw_data)
            
            # Convert to message object
            message = JetStreamMessage(
                did=data.get('did'),
                time_us=data.get('time_us'),
                kind=data.get('kind', 'commit'),
                commit=data.get('commit'),
                identity=data.get('identity'),
                account=data.get('account')
            )
            
            return message
            
        except Exception as e:
            logger.debug(f"Error parsing message: {e}")
            return None
    
    async def messages(self) -> AsyncGenerator[JetStreamMessage, None]:
        """
        Async generator yielding JetStream messages
        """
        self.running = True
        
        while self.running:
            try:
                if not self.ws:
                    await self.connect()
                
                # Set a longer timeout for receiving messages to get better throughput
                self.ws.settimeout(5.0)
                
                try:
                    raw_data = self.ws.recv()
                    message = self._parse_message(raw_data)
                    
                    if message:
                        yield message
                        
                    # Yield control to the event loop after processing a message
                    await asyncio.sleep(0)
                        
                except websocket.WebSocketTimeoutException:
                    # Timeout is normal, yield control and continue
                    await asyncio.sleep(0.001)
                    continue
                    
            except websocket.WebSocketConnectionClosedException:
                logger.warning("WebSocket connection closed, reconnecting...")
                await self._reconnect()
                await asyncio.sleep(1.0)  # Wait before retrying
            except Exception as e:
                logger.error(f"Error receiving message: {e}")
                await self._reconnect()
                await asyncio.sleep(1.0)  # Wait before retrying
    
    async def _reconnect(self):
        """Handle reconnection with exponential backoff"""
        if self.ws:
            try:
                self.ws.close()
            except:
                pass
            self.ws = None
        
        logger.info(f"Waiting {self.reconnect_delay}s before reconnecting...")
        await asyncio.sleep(self.reconnect_delay)
        
        # Exponential backoff
        self.reconnect_delay = min(self.reconnect_delay * 2, self.max_reconnect_delay)
    
    async def close(self):
        """Close WebSocket connection"""
        self.running = False
        if self.ws:
            try:
                self.ws.close()
            except:
                pass
            self.ws = None
            logger.info("Disconnected from JetStream")
