# Bluesky Feed Generator with JetStream and NLP

A scalable, modular Python feed generator for Bluesky that uses JetStream for efficient real-time data streaming and advanced NLP for intelligent content analysis.

## 🚀 Features

- **JetStream Integration**: Efficient real-time data streaming with ~99% bandwidth reduction through compression
- **Advanced NLP**: Sentiment analysis, haiku detection, semantic similarity, and topic extraction
- **Modular Feed System**: Easy to add new feed types and algorithms
- **Production Ready**: Includes API server, monitoring, caching, and database storage
- **High Performance**: Async processing, connection pooling, and batch operations
- **Bluesky Compatible**: Standard feed generator API endpoints

## 📦 Quick Start

### Prerequisites

- Python 3.9+
- Docker & Docker Compose (for full deployment)
- 2GB+ RAM (for NLP models)

### Local Development

1. **Clone and setup**:
```bash
git clone <your-repo>
cd bluesky_feedgen
cp .env.example .env
```

2. **Install dependencies**:
```bash
pip install -r requirements.txt
```

3. **Download NLP models** (optional but recommended):
```bash
python -c "import nltk; nltk.download('vader_lexicon'); nltk.download('punkt')"
python -m spacy download en_core_web_sm
```

4. **Run the application**:
```bash
python main.py
```

The API will be available at `http://localhost:8080`

### Docker Deployment

1. **Start all services**:
```bash
docker-compose up -d
```

This starts:
- Feed generator on port 8080
- Redis cache on port 6379
- PostgreSQL database on port 5432
- Prometheus metrics on port 9091
- Grafana dashboard on port 3000

## 🏗️ Architecture

```
┌──────────────┐     ┌──────────────┐     ┌──────────────┐
│   JetStream  │────▶│  Feed Engine │────▶│Feed Generator│
│  WebSocket   │     │   (Filter/   │     │   Modules    │
│              │     │   Process)   │     │              │
└──────────────┘     └──────────────┘     └──────────────┘
                              │
                              ▼
                     ┌──────────────┐
                     │   NLP Layer  │
                     │  (Sentiment, │
                     │   Haiku,etc) │
                     └──────────────┘
```

## 📊 Available Feeds

### Sentiment-Based Feeds
- **Positive Vibes** (`positive-vibes`): Uplifting, positive content
- **Negative Sentiment Monitor** (`negative-sentiment`): For moderation purposes
- **Neutral & Informational** (`neutral-news`): Objective, factual content

### Creative Content Feeds  
- **Haiku Garden** (`haiku-garden`): Perfect 5-7-5 syllable haikus
- **Short Poetry** (`short-poetry`): Brief poetic expressions

### Topic-Specific Feeds
- **Technology** (`topic-technology`): Tech, programming, AI discussions
- **Science** (`topic-science`): Research, discoveries, scientific content
- **Art & Culture** (`topic-art-culture`): Creative and cultural content
- **News & Events** (`news-events`): Current events and breaking news

### Semantic Feeds
- **AI & ML Discussion** (`ai-ml-discussion`): Artificial intelligence topics
- **Climate & Environment** (`climate-discussion`): Sustainability, climate change

## 🔌 API Endpoints

### Core Endpoints
- `GET /feeds` - List all available feeds
- `GET /feeds/{feed_id}?limit=50` - Get posts from specific feed
- `GET /health` - Health check
- `GET /metrics` - Processing metrics
- `GET /stats` - Detailed statistics

### Bluesky-Compatible Endpoints
- `GET /.well-known/did.json` - DID document
- `GET /xrpc/app.bsky.feed.describeFeedGenerator` - Feed description
- `GET /xrpc/app.bsky.feed.getFeedSkeleton` - Feed skeleton

### Example Usage

```bash
# List all feeds
curl http://localhost:8080/feeds

# Get positive sentiment feed
curl http://localhost:8080/feeds/positive-vibes?limit=20

# Check system health
curl http://localhost:8080/health
```

## 🧠 Adding Custom Feeds

### 1. Create a New Feed Class

Create `feed_generators/my_custom_feed.py`:

```python
from .base import BaseFeedGenerator

class MyCustomFeed(BaseFeedGenerator):
    def __init__(self):
        super().__init__(
            feed_id="my-custom-feed",
            name="My Custom Feed", 
            description="Description of my feed"
        )
    
    async def should_include(self, post, nlp_result):
        # Your inclusion logic here
        text = self.get_post_text(post)
        return "keyword" in text.lower()
    
    async def calculate_score(self, post, nlp_result):
        # Your scoring logic here
        return 0.8  # Score between 0.0 and 1.0
```

### 2. Register the Feed

Add to `feed_engine.py` in the `_init_feeds()` method:

```python
from feed_generators.my_custom_feed import MyCustomFeed

def _init_feeds(self):
    # ... existing feeds ...
    self.feeds.append(MyCustomFeed())
```

### 3. Advanced NLP Integration

```python
class SmartTopicFeed(BaseFeedGenerator):
    async def should_include(self, post, nlp_result):
        # Use sentiment analysis
        if hasattr(nlp_result, 'sentiment'):
            sentiment = nlp_result.sentiment.get('combined_score', 0)
            if sentiment < 0.5:
                return False
        
        # Use semantic similarity
        text = self.get_post_text(post)
        similarity = await self.nlp_processor.compute_semantic_similarity(
            text, "machine learning"
        )
        return similarity > 0.7
```

## 🔧 Configuration

### Environment Variables

Key configuration options in `.env`:

```bash
# JetStream
JETSTREAM_URL=wss://jetstream1.us-west.bsky.network/subscribe
JETSTREAM_COMPRESS=true

# API Server
API_HOST=0.0.0.0
API_PORT=8080

# NLP Features
NLP_ENABLE_SENTIMENT=true
NLP_ENABLE_HAIKU=true
NLP_ENABLE_SEMANTIC=true

# Performance
DEBUG=false
WORKER_THREADS=4
MAX_QUEUE_SIZE=100000
SKIP_REPLIES=true
```

### NLP Model Configuration

Customize NLP models in `config.py`:

```python
@dataclass
class NLPConfig:
    sentiment_model: str = "cardiffnlp/twitter-roberta-base-sentiment"
    semantic_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    min_confidence: float = 0.7
```

## 📈 Monitoring & Performance

### Metrics Available
- Posts processed per second
- Feed-specific inclusion rates
- Error rates and types
- Memory usage
- NLP processing times

### Performance Optimizations
- **Multithreaded Processing**: Configurable worker threads for parallel post processing
- **Processing Queue**: Non-blocking queue with automatic overflow management  
- **Reply Filtering**: Skip reply posts for better performance (configurable)
- **Async Processing**: All operations are async
- **Batch Operations**: Messages processed in batches
- **Caching**: Redis for semantic embeddings
- **Connection Pooling**: Efficient WebSocket management
- **Memory Management**: Automatic cleanup and trimming

### Performance Configuration
- `WORKER_THREADS`: Number of worker threads for processing (default: 4)
- `MAX_QUEUE_SIZE`: Maximum queue size before clearing old posts (default: 100,000)
- `SKIP_REPLIES`: Skip reply posts for better performance (default: true)

### Scaling Recommendations
- **Memory**: 4GB+ for full NLP models
- **CPU**: Multi-core recommended for NLP processing
- **Network**: Stable connection for JetStream
- **Storage**: PostgreSQL for persistence, Redis for caching

## 🧪 Testing

### Run Tests
```bash
# Test API server
python main.py test-api

# Test NLP processing
python main.py test-nlp

# Full test suite
pytest tests/
```

### Manual Testing
```bash
# Check feed processing
curl http://localhost:8080/feeds/positive-vibes

# Monitor metrics
curl http://localhost:8080/metrics

# Debug feed configurations
curl http://localhost:8080/debug/feeds
```

## 🔍 Troubleshooting

### Common Issues

1. **Import Errors**: Install all dependencies with `pip install -r requirements.txt`

2. **NLP Models Not Loading**: 
   ```bash
   python -c "import nltk; nltk.download('vader_lexicon')"
   python -m spacy download en_core_web_sm
   ```

3. **JetStream Connection Issues**: Check network connectivity and firewall settings

4. **Memory Issues**: Reduce NLP model complexity or increase available RAM

5. **Low Feed Activity**: Check if filters are too restrictive

### Debug Mode

Enable debug logging:
```bash
export DEBUG=true
python main.py
```

### Monitoring Logs

```bash
# Follow application logs
docker-compose logs -f feed-generator

# Check specific component
docker-compose logs redis
docker-compose logs postgres
```

## 🚀 Deployment

### Production Deployment

1. **Environment Setup**:
```bash
cp .env.example .env
# Edit .env with production values
```

2. **SSL/TLS**: Use reverse proxy (nginx) with SSL certificates

3. **Monitoring**: Configure Prometheus + Grafana

4. **Backup**: Regular database backups

5. **Scaling**: Multiple instances with load balancer

### Security Considerations

- Use app passwords for Bluesky authentication
- Secure database credentials
- Enable firewall rules
- Regular security updates
- Monitor for abuse

## 📚 Advanced Features

### Semantic Similarity

Uses sentence transformers for advanced content matching:

```python
# Built-in semantic feeds
similarity = await nlp_processor.compute_semantic_similarity(
    post_text, "climate change"
)
```

### Haiku Detection

Advanced syllable counting with poetic structure analysis:

```python
# Detects 5-7-5 patterns with nature/emotion bonuses
if nlp_result.is_haiku:
    score += nature_word_bonus + structure_bonus
```

### Sentiment Analysis

Multi-model approach combining VADER and transformers:

```python
# Combines social media optimized + transformer models
sentiment = {
    'vader': vader_scores,
    'transformer': roberta_scores,  
    'combined_score': weighted_average
}
```

## 🤝 Contributing

1. Fork the repository
2. Create feature branch (`git checkout -b feature/amazing-feed`)
3. Add your feed generator in `feed_generators/`
4. Register it in `feed_engine.py`
5. Add tests in `tests/`
6. Submit pull request

### Feed Generator Guidelines

- Extend `BaseFeedGenerator`
- Implement `should_include()` and `calculate_score()`
- Use `self.get_post_text()` for text extraction
- Handle errors gracefully
- Add comprehensive docstrings
- Include example usage

## 📄 License

MIT License - see LICENSE file for details.

## 🙏 Acknowledgments

- [Bluesky Team](https://github.com/bluesky-social) for JetStream and AT Protocol
- [MarshalX](https://github.com/MarshalX/bluesky-feed-generator) for the original feed generator template
- [Dave Peck](https://davepeck.org/) for JetStream integration examples
- NLP library maintainers (Transformers, spaCy, NLTK, VADER)

---

**Happy feed generating! 🦋✨**
