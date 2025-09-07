#!/usr/bin/env python3
"""
CLI tool for managing and testing the Bluesky Feed Generator
"""
import asyncio
import click
import json
import sys
from datetime import datetime
from pathlib import Path

# Add the project directory to the path
sys.path.insert(0, str(Path(__file__).parent))

from config import Config
from feed_engine import FeedEngine
from nlp_processor import NLPProcessor
from utils import DataExporter, HealthChecker, PerformanceMonitor

@click.group()
def cli():
    """Bluesky Feed Generator CLI Tool"""
    pass

@cli.command()
@click.option('--host', default='localhost', help='API host')
@click.option('--port', default=8080, help='API port')
def status(host, port):
    """Check the status of a running feed generator"""
    import requests
    
    try:
        response = requests.get(f'http://{host}:{port}/health', timeout=5)
        if response.status_code == 200:
            data = response.json()
            click.echo(f"✅ Feed generator is {data['status']}")
            click.echo(f"Engine running: {data.get('engine_running', 'unknown')}")
            click.echo(f"Active feeds: {data.get('feeds_active', 'unknown')}")
        else:
            click.echo(f"❌ API returned status {response.status_code}")
    except requests.exceptions.RequestException as e:
        click.echo(f"❌ Cannot connect to feed generator: {e}")

@cli.command()
@click.option('--host', default='localhost', help='API host')
@click.option('--port', default=8080, help='API port')
def list_feeds(host, port):
    """List all available feeds"""
    import requests
    
    try:
        response = requests.get(f'http://{host}:{port}/feeds', timeout=10)
        if response.status_code == 200:
            data = response.json()
            feeds = data['feeds']
            
            click.echo(f"📊 Found {len(feeds)} feeds:")
            click.echo()
            
            for feed in feeds:
                click.echo(f"🔸 {feed['name']} ({feed['id']})")
                click.echo(f"   {feed['description']}")
                click.echo(f"   Posts: {feed['post_count']}")
                click.echo(f"   Last update: {feed['last_update']}")
                click.echo()
        else:
            click.echo(f"❌ API returned status {response.status_code}")
    except requests.exceptions.RequestException as e:
        click.echo(f"❌ Cannot connect to feed generator: {e}")

@cli.command()
@click.argument('feed_id')
@click.option('--limit', default=10, help='Number of posts to show')
@click.option('--host', default='localhost', help='API host')  
@click.option('--port', default=8080, help='API port')
def show_feed(feed_id, limit, host, port):
    """Show posts from a specific feed"""
    import requests
    
    try:
        response = requests.get(
            f'http://{host}:{port}/feeds/{feed_id}?limit={limit}', 
            timeout=10
        )
        if response.status_code == 200:
            data = response.json()
            posts = data['posts']
            
            click.echo(f"📰 {feed_id} - Latest {len(posts)} posts:")
            click.echo()
            
            for i, post in enumerate(posts, 1):
                click.echo(f"{i}. Score: {post['score']:.2f}")
                click.echo(f"   Author: {post['author']}")
                click.echo(f"   Text: {post['text'][:100]}...")
                click.echo(f"   Created: {post['created_at']}")
                click.echo()
        elif response.status_code == 404:
            click.echo(f"❌ Feed '{feed_id}' not found")
        else:
            click.echo(f"❌ API returned status {response.status_code}")
    except requests.exceptions.RequestException as e:
        click.echo(f"❌ Cannot connect to feed generator: {e}")

@cli.command()
@click.argument('text')
def test_nlp(text):
    """Test NLP analysis on a text sample"""
    async def run_test():
        config = Config()
        nlp = NLPProcessor(config.nlp)
        
        click.echo(f"🧠 Analyzing: '{text}'")
        click.echo()
        
        result = await nlp.analyze(text)
        
        # Sentiment
        if result.sentiment:
            sentiment = result.sentiment
            click.echo("📊 Sentiment Analysis:")
            if 'combined_score' in sentiment:
                score = sentiment['combined_score']
                if score > 0.1:
                    sentiment_label = "Positive 😊"
                elif score < -0.1:
                    sentiment_label = "Negative 😞"
                else:
                    sentiment_label = "Neutral 😐"
                click.echo(f"   Overall: {sentiment_label} (score: {score:.3f})")
            
            if 'vader' in sentiment:
                vader = sentiment['vader']
                click.echo(f"   VADER: pos={vader['positive']:.2f}, neg={vader['negative']:.2f}, neu={vader['neutral']:.2f}")
        
        # Haiku detection
        click.echo(f"\n🌸 Haiku Detection: {'Yes ✓' if result.is_haiku else 'No ✗'}")
        if result.is_haiku and result.haiku_lines:
            click.echo("   Lines:")
            for line in result.haiku_lines:
                click.echo(f"     {line}")
        
        # Topics
        if result.topics:
            click.echo(f"\n🏷️  Topics: {', '.join(result.topics)}")
        
        # Text properties
        word_count = len(text.split())
        char_count = len(text)
        click.echo(f"\n📝 Text Properties:")
        click.echo(f"   Words: {word_count}")
        click.echo(f"   Characters: {char_count}")
    
    asyncio.run(run_test())

@cli.command()
@click.option('--output', '-o', help='Output filename', required=True)
@click.option('--format', 'export_format', type=click.Choice(['json', 'csv']), default='json', help='Export format')
@click.option('--host', default='localhost', help='API host')
@click.option('--port', default=8080, help='API port')
def export(output, export_format, host, port):
    """Export feed data"""
    import requests
    
    try:
        # Get feed list
        response = requests.get(f'http://{host}:{port}/feeds', timeout=10)
        if response.status_code != 200:
            click.echo(f"❌ Cannot fetch feeds: HTTP {response.status_code}")
            return
        
        feeds_data = response.json()['feeds']
        
        if export_format == 'json':
            # Export all feeds to JSON
            export_data = {
                'exported_at': datetime.utcnow().isoformat(),
                'feeds': []
            }
            
            for feed_info in feeds_data:
                feed_id = feed_info['id']
                
                # Get feed posts
                posts_response = requests.get(
                    f'http://{host}:{port}/feeds/{feed_id}?limit=100', 
                    timeout=10
                )
                if posts_response.status_code == 200:
                    posts_data = posts_response.json()
                    feed_info['posts'] = posts_data['posts']
                
                export_data['feeds'].append(feed_info)
            
            with open(output, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False)
            
            click.echo(f"✅ Exported {len(feeds_data)} feeds to {output}")
        
        else:  # CSV format
            click.echo("❌ CSV export not implemented for CLI tool")
            click.echo("Use the Python API: utils.DataExporter.export_to_csv()")
    
    except requests.exceptions.RequestException as e:
        click.echo(f"❌ Cannot connect to feed generator: {e}")

@cli.command()
@click.option('--duration', default=30, help='Test duration in seconds')
def benchmark(duration):
    """Run a simple benchmark of NLP processing"""
    async def run_benchmark():
        config = Config()
        nlp = NLPProcessor(config.nlp)
        monitor = PerformanceMonitor()
        
        test_texts = [
            "I absolutely love this amazing day! The weather is perfect!",
            "This is terrible and I hate everything about it.",
            "The research shows that artificial intelligence is advancing rapidly.",
            "old pond\nfrog jumps in\nwater's sound",
            "Breaking news: Major discovery in quantum computing announced today",
            "Just had the most incredible experience at the art gallery",
            "Climate change is one of the most pressing issues of our time",
            "Building scalable systems with Python and modern frameworks"
        ]
        
        click.echo(f"🚀 Running NLP benchmark for {duration} seconds...")
        
        start_time = asyncio.get_event_loop().time()
        processed_count = 0
        
        while (asyncio.get_event_loop().time() - start_time) < duration:
            text = test_texts[processed_count % len(test_texts)]
            
            monitor.start_timer('nlp_analysis')
            await nlp.analyze(text)
            monitor.end_timer('nlp_analysis')
            
            processed_count += 1
            
            if processed_count % 10 == 0:
                elapsed = asyncio.get_event_loop().time() - start_time
                rate = processed_count / elapsed
                click.echo(f"   Processed: {processed_count}, Rate: {rate:.2f}/sec")
            
            await asyncio.sleep(0.01)  # Small delay to prevent overwhelming
        
        # Results
        elapsed = asyncio.get_event_loop().time() - start_time
        final_rate = processed_count / elapsed
        avg_time = monitor.get_average_time('nlp_analysis')
        
        click.echo()
        click.echo("📊 Benchmark Results:")
        click.echo(f"   Total processed: {processed_count}")
        click.echo(f"   Duration: {elapsed:.2f} seconds")
        click.echo(f"   Average rate: {final_rate:.2f} texts/second")
        click.echo(f"   Average processing time: {avg_time*1000:.1f}ms")
    
    asyncio.run(run_benchmark())

@cli.command()
def validate_config():
    """Validate the current configuration"""
    from utils import ConfigValidator
    
    try:
        config = Config()
        click.echo("🔍 Validating configuration...")
        
        # Validate JetStream config
        jetstream_errors = ConfigValidator.validate_jetstream_config(config.jetstream)
        if jetstream_errors:
            click.echo("❌ JetStream configuration errors:")
            for error in jetstream_errors:
                click.echo(f"   - {error}")
        else:
            click.echo("✅ JetStream configuration valid")
        
        # Validate NLP config
        nlp_errors = ConfigValidator.validate_nlp_config(config.nlp)
        if nlp_errors:
            click.echo("❌ NLP configuration errors:")
            for error in nlp_errors:
                click.echo(f"   - {error}")
        else:
            click.echo("✅ NLP configuration valid")
        
        # Validate feed config
        feed_errors = ConfigValidator.validate_feed_config(config.feed)
        if feed_errors:
            click.echo("❌ Feed configuration errors:")
            for error in feed_errors:
                click.echo(f"   - {error}")
        else:
            click.echo("✅ Feed configuration valid")
        
        total_errors = len(jetstream_errors) + len(nlp_errors) + len(feed_errors)
        if total_errors == 0:
            click.echo("\n🎉 All configuration is valid!")
        else:
            click.echo(f"\n⚠️  Found {total_errors} configuration issues")
            sys.exit(1)
    
    except Exception as e:
        click.echo(f"❌ Error loading configuration: {e}")
        sys.exit(1)

@cli.command()
@click.option('--check-deps', is_flag=True, help='Check Python dependencies')
@click.option('--check-models', is_flag=True, help='Check NLP models')
def doctor(check_deps, check_models):
    """Run diagnostic checks"""
    click.echo("🩺 Running diagnostic checks...")
    
    # Check Python version
    import sys
    python_version = sys.version_info
    if python_version >= (3, 9):
        click.echo(f"✅ Python {python_version.major}.{python_version.minor}.{python_version.micro}")
    else:
        click.echo(f"❌ Python {python_version.major}.{python_version.minor} (3.9+ required)")
    
    # Check dependencies
    if check_deps:
        click.echo("\n📦 Checking dependencies...")
        
        required_packages = [
            'websocket-client', 'aiohttp', 'pydantic', 'zstandard',
            'transformers', 'torch', 'nltk', 'textblob', 'vaderSentiment'
        ]
        
        for package in required_packages:
            try:
                __import__(package.replace('-', '_'))
                click.echo(f"✅ {package}")
            except ImportError:
                click.echo(f"❌ {package} (missing)")
    
    # Check NLP models
    if check_models:
        click.echo("\n🧠 Checking NLP models...")
        
        # Check NLTK data
        try:
            import nltk
            nltk.data.find('vader_lexicon')
            click.echo("✅ NLTK VADER lexicon")
        except LookupError:
            click.echo("❌ NLTK VADER lexicon (run: python -c \"import nltk; nltk.download('vader_lexicon')\")")
        
        # Check spaCy model
        try:
            import spacy
            spacy.load('en_core_web_sm')
            click.echo("✅ spaCy English model")
        except OSError:
            click.echo("⚠️  spaCy English model (optional, run: python -m spacy download en_core_web_sm)")
    
    click.echo("\n🏥 Diagnostics complete!")

if __name__ == '__main__':
    cli()
