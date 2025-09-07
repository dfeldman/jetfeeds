"""
Database-enabled feed API with cursor pagination
"""
import asyncio
import json
import logging
from datetime import datetime
from typing import Dict, Any, List, Optional
import html

from aiohttp import web, web_request
from aiohttp.web_response import Response
import aiohttp_cors

from cursor_utils import create_feed_cursor, parse_feed_cursor, create_user_feed_cursor

logger = logging.getLogger(__name__)

def generate_base_template(title: str, content: str) -> str:
    """Generate a base HTML template"""
    return f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{html.escape(title)}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f5f5f5;
            line-height: 1.6;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
            background: white;
            padding: 20px;
            border-radius: 8px;
            box-shadow: 0 2px 10px rgba(0,0,0,0.1);
        }}
        h1, h2 {{
            color: #333;
            border-bottom: 2px solid #0066cc;
            padding-bottom: 10px;
        }}
        .nav {{
            margin-bottom: 20px;
            padding: 10px 0;
            border-bottom: 1px solid #ddd;
        }}
        .nav a {{
            color: #0066cc;
            text-decoration: none;
            margin-right: 20px;
            font-weight: 500;
        }}
        .nav a:hover {{
            text-decoration: underline;
        }}
        .feed-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
            gap: 20px;
            margin-top: 20px;
        }}
        .feed-card {{
            border: 1px solid #ddd;
            border-radius: 8px;
            padding: 15px;
            background: #fafafa;
        }}
        .feed-title {{
            color: #0066cc;
            font-weight: bold;
            margin-bottom: 5px;
        }}
        .feed-description {{
            color: #666;
            font-size: 0.9em;
            margin-bottom: 10px;
        }}
        .feed-stats {{
            font-size: 0.8em;
            color: #999;
        }}
        .post {{
            border: 1px solid #e0e0e0;
            border-radius: 6px;
            padding: 15px;
            margin-bottom: 15px;
            background: white;
        }}
        .post-text {{
            margin-bottom: 10px;
            color: #333;
        }}
        .post-meta {{
            font-size: 0.8em;
            color: #666;
            display: flex;
            justify-content: space-between;
            align-items: center;
            flex-wrap: wrap;
            gap: 10px;
        }}
        .post-score {{
            background: #0066cc;
            color: white;
            padding: 2px 6px;
            border-radius: 3px;
            font-weight: bold;
        }}
        .bsky-link {{
            color: #0066cc;
            text-decoration: none;
            padding: 2px 6px;
            border: 1px solid #0066cc;
            border-radius: 3px;
            font-size: 0.8em;
            transition: all 0.2s ease;
        }}
        .bsky-link:hover {{
            background: #0066cc;
            color: white;
            text-decoration: none;
        }}
        .profile-info {{
            font-size: 0.85em;
            color: #666;
            margin-top: 8px;
            padding: 8px;
            background: #f8f9fa;
            border-radius: 4px;
            border-left: 3px solid #0066cc;
        }}
        .profile-info strong {{
            color: #333;
        }}
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 15px;
            margin-top: 15px;
        }}
        .stats-section {{
            margin-bottom: 30px;
        }}
        .stats-section h3 {{
            color: #333;
            margin-bottom: 15px;
            padding-bottom: 8px;
            border-bottom: 2px solid #0066cc;
            font-size: 1.2em;
        }}
        .stat-card {{
            background: #f8f9fa;
            border: 1px solid #dee2e6;
            border-radius: 8px;
            padding: 20px;
            text-align: center;
            transition: all 0.2s ease;
        }}
        .stat-card:hover {{
            box-shadow: 0 4px 8px rgba(0,0,0,0.1);
            transform: translateY(-2px);
        }}
        .status-card {{
            background: linear-gradient(135deg, #28a745, #20c997);
            color: white;
        }}
        .status-card .stat-value {{
            color: white;
        }}
        .status-card .stat-label {{
            color: rgba(255,255,255,0.9);
        }}
        .feed-type-card {{
            border: none;
        }}
        .stat-value {{
            font-size: 2em;
            font-weight: bold;
            color: #0066cc;
        }}
        .stat-label {{
            color: #666;
            margin-top: 5px;
            font-size: 0.9em;
        }}
        .feed-selector {{
            margin: 20px 0;
            padding: 10px;
            background: #f0f0f0;
            border-radius: 5px;
        }}
        .feed-selector select {{
            padding: 8px;
            border-radius: 4px;
            border: 1px solid #ccc;
            margin-right: 10px;
        }}
        .refresh-note {{
            color: #666;
            font-style: italic;
            margin-top: 10px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="nav">
            <a href="/web">Home</a>
            <a href="/web/feeds">All Feeds</a>
            <a href="/web/stats">Statistics</a>
            <a href="/feeds">API Feeds</a>
            <a href="/stats">API Stats</a>
        </div>
        {content}
    </div>
</body>
</html>
"""

def generate_home_page(feeds_info: list) -> str:
    """Generate the home page showing all feeds overview"""
    feed_cards = ""
    for feed in feeds_info:
        feed_cards += f"""
        <div class="feed-card">
            <div class="feed-title">
                <a href="/web/feed/{feed['id']}">{html.escape(feed['name'])}</a>
            </div>
            <div class="feed-description">{html.escape(feed.get('description', ''))}</div>
            <div class="feed-stats">
                Posts: {feed.get('post_count', 0)} | 
                Last Update: {feed.get('last_update', 'Unknown')}
            </div>
        </div>
        """
    
    content = f"""
        <h1>Database-Enabled Bluesky Feed Generator</h1>
        <p>This interface helps you debug and understand the database feed system by showing recent posts and statistics.</p>
        
        <h2>Available Feeds ({len(feeds_info)})</h2>
        <div class="feed-grid">
            {feed_cards}
        </div>
        
        <div class="refresh-note">
            Data is captured at page load time. Refresh to see latest updates.
        </div>
    """
    
    return generate_base_template("Database Bluesky Feed Generator", content)

def generate_feed_page(feed_info: dict, posts: list, sort_by_score: bool = False) -> str:
    """Generate a page showing posts for a specific feed"""
    posts_html = ""
    for i, post in enumerate(posts):
        # Format timestamp
        try:
            created_at = datetime.fromisoformat(post['created_at'].replace('Z', '+00:00'))
            time_str = created_at.strftime('%Y-%m-%d %H:%M:%S UTC')
        except:
            time_str = post.get('created_at', 'Unknown')
        
        # Convert AT-URI to bsky.app URL
        bsky_url = ""
        uri = post.get('uri', '')
        if uri.startswith('at://'):
            try:
                # Parse AT-URI: at://did:plc:abc123/app.bsky.feed.post/3k44klz2bx22r
                parts = uri.split('/')
                if len(parts) >= 5 and parts[3] == 'app.bsky.feed.post':
                    did = parts[2]
                    post_id = parts[4]
                    bsky_url = f"https://bsky.app/profile/{did}/post/{post_id}"
            except:
                pass  # If parsing fails, just don't include the link
        
        # Create link to post if we have a valid bsky.app URL
        link_html = ""
        if bsky_url:
            link_html = f'<a href="{bsky_url}" target="_blank" class="bsky-link">🔗 View on Bluesky</a>'
        
        # Extract profile information if available (from profiler)
        profile_html = ""
        if 'profile' in post:
            profile = post['profile']
            profile_html = f"""
            <div class="profile-info" style="font-size: 0.85em; color: #666; margin-top: 8px; padding: 8px; background: #f8f9fa; border-radius: 4px;">
                <strong>@{html.escape(profile.get('handle', 'unknown'))}</strong> | 
                👥 {profile.get('followers', 0):,} followers | 
                📝 {profile.get('posts', 0):,} posts | 
                📊 {profile.get('recent_posts_count', 0)} recent posts | 
                ❤️ {profile.get('recent_posts_likes', 0):,} recent likes
                {' | 🌍 English' if profile.get('recent_posts_english') else ''}
            </div>
            """
        
        posts_html += f"""
        <div class="post">
            <div class="post-text">{html.escape(post.get('text', ''))}</div>
            <div class="post-meta">
                <span>#{i+1} | {time_str}</span>
                <span class="post-score">Score: {post.get('score', 0):.3f}</span>
                <span class="like-count">❤️ {post.get('like_count', 0)} likes</span>
                {f'<span>{link_html}</span>' if link_html else ''}
            </div>
            {profile_html}
        </div>
        """
    
    # Generate sorting controls
    feed_id = feed_info.get('id', '')
    current_sort = 'score' if sort_by_score else 'chronological'
    other_sort = 'chronological' if sort_by_score else 'score'
    other_sort_label = 'Newest First' if sort_by_score else 'By Relevance Score'
    current_sort_label = 'By Relevance Score' if sort_by_score else 'Newest First'
    
    sorting_controls = f"""
    <div class="sorting-controls" style="margin: 20px 0; padding: 15px; background: #f5f5f5; border-radius: 5px;">
        <strong>Current Sort:</strong> {current_sort_label}
        <br><br>
        <a href="?sort={other_sort}" class="sort-link" style="background: #1976d2; color: white; padding: 8px 16px; text-decoration: none; border-radius: 4px;">
            Switch to: {other_sort_label}
        </a>
    </div>
    """
    
    content = f"""
        <h1>{html.escape(feed_info.get('name', 'Unknown Feed'))}</h1>
        <p><strong>Description:</strong> {html.escape(feed_info.get('description', ''))}</p>
        <p><strong>Feed ID:</strong> {html.escape(feed_info.get('id', ''))}</p>
        <p><strong>Total Posts:</strong> {feed_info.get('post_count', 0)}</p>
        
        {sorting_controls}
        
        <h2>Recent Posts ({len(posts)} shown)</h2>
        {posts_html if posts else '<p>No posts available in this feed.</p>'}
        
        <div class="refresh-note">
            Showing up to 100 most recent posts. Refresh to see latest updates.
        </div>
    """
    
    return generate_base_template(f"{feed_info.get('name', 'Feed')} - Posts", content)

def generate_stats_page(engine_stats: dict, feeds_info: list) -> str:
    """Generate statistics page"""
    
    # Calculate totals
    total_posts = sum(feed.get('post_count', 0) for feed in feeds_info)
    
    # Count feed types
    semantic_count = sum(1 for feed in feeds_info if feed.get('type') == 'semantic')
    keyword_count = sum(1 for feed in feeds_info if feed.get('type') == 'keyword')
    custom_count = sum(1 for feed in feeds_info if feed.get('type') not in ['semantic', 'keyword'])
    
    # Format runtime and rates
    runtime_hours = engine_stats.get('runtime_seconds', 0) / 3600
    runtime_days = runtime_hours / 24
    raw_msg_rate = engine_stats.get('raw_messages_per_second', 0)
    processed_rate = engine_stats.get('rate_per_second', 0)
    prefilter_pass_rate = engine_stats.get('prefilter_pass_rate', 0)
    
    # System Overview Section
    system_overview = f"""
        <div class="stats-section">
            <h3>🚀 System Overview</h3>
            <div class="stats-grid">
                <div class="stat-card status-card">
                    <div class="stat-value">{'🟢 Running' if engine_stats.get('running', False) else '🔴 Stopped'}</div>
                    <div class="stat-label">System Status</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{runtime_days:.1f} days</div>
                    <div class="stat-label">Uptime</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('worker_threads', 0)}</div>
                    <div class="stat-label">Worker Threads</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{'✅ Active' if engine_stats.get('executor_active', False) else '❌ Inactive'}</div>
                    <div class="stat-label">Thread Pool</div>
                </div>
            </div>
        </div>
    """
    
    # JetStream & Message Flow Section
    jetstream_section = f"""
        <div class="stats-section">
            <h3>📡 JetStream & Message Flow</h3>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('raw_messages_count', 0):,}</div>
                    <div class="stat-label">Raw Messages Received</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{raw_msg_rate:.1f}/sec</div>
                    <div class="stat-label">Message Rate</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('prefiltered_count', 0):,}</div>
                    <div class="stat-label">Messages Prefiltered</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{prefilter_pass_rate:.1f}%</div>
                    <div class="stat-label">Prefilter Pass Rate</div>
                </div>
            </div>
        </div>
    """
    
    # Scoreboard Section
    scoreboard_section = f"""
        <div class="stats-section">
            <h3>🏆 Scoreboard (Like Tracking)</h3>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('in_scoreboard', 0):,}</div>
                    <div class="stat-label">Posts Currently Tracked</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('retention_seconds', 'N/A')}s</div>
                    <div class="stat-label">Retention Period</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('likes_seen', 0):,}</div>
                    <div class="stat-label">Likes Processed</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('successful_likes', 0):,}</div>
                    <div class="stat-label">Likes Matched to Posts</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('scoreboard_expired', 0):,}</div>
                    <div class="stat-label">Posts Expired & Sent</div>
                </div>
            </div>
        </div>
    """
    
    # Feed Engine Processing Section
    processing_section = f"""
        <div class="stats-section">
            <h3>⚙️ Feed Engine Processing</h3>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('processed_count', 0):,}</div>
                    <div class="stat-label">Posts Processed</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{processed_rate:.2f}/sec</div>
                    <div class="stat-label">Processing Rate</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('queued_count', 0):,}</div>
                    <div class="stat-label">Posts Queued</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('queue_size', 0):,}</div>
                    <div class="stat-label">Current Queue Size</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('dropped_count', 0):,}</div>
                    <div class="stat-label">Posts Dropped</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('ignored_count', 0):,}</div>
                    <div class="stat-label">Posts Ignored</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{engine_stats.get('error_count', 0):,}</div>
                    <div class="stat-label">Processing Errors</div>
                </div>
            </div>
        </div>
    """
    
    # Profile Cache & API Section (if profiler enabled)
    profiler_section = ""
    if engine_stats.get('profiler_enabled', False):
        cache_hit_rate = 0
        total_requests = engine_stats.get('profiler_cache_hits', 0) + engine_stats.get('profiler_cache_misses', 0)
        if total_requests > 0:
            cache_hit_rate = (engine_stats.get('profiler_cache_hits', 0) / total_requests) * 100
            
        profiler_section = f"""
            <div class="stats-section">
                <h3>👥 Profile Cache & API</h3>
                <div class="stats-grid">
                    <div class="stat-card">
                        <div class="stat-value">{engine_stats.get('profiler_posts_processed', 0):,}</div>
                        <div class="stat-label">Profile Requests</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">{engine_stats.get('profiler_queue_size', 0):,}</div>
                        <div class="stat-label">Profiler Queue Size</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">{engine_stats.get('profiler_cache_hits', 0):,}</div>
                        <div class="stat-label">Cache Hits</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">{engine_stats.get('profiler_cache_misses', 0):,}</div>
                        <div class="stat-label">Cache Misses</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">{cache_hit_rate:.1f}%</div>
                        <div class="stat-label">Cache Hit Rate</div>
                    </div>
                    <div class="stat-card">
                        <div class="stat-value">{engine_stats.get('profiler_api_calls', 0):,}</div>
                        <div class="stat-label">API Calls Made</div>
                    </div>
                </div>
            </div>
        """
    
    # Feed Statistics Section
    feeds_section = f"""
        <div class="stats-section">
            <h3>📊 Feed Statistics</h3>
            <div class="stats-grid">
                <div class="stat-card">
                    <div class="stat-value">{total_posts:,}</div>
                    <div class="stat-label">Total Posts in Feeds</div>
                </div>
                <div class="stat-card">
                    <div class="stat-value">{len(feeds_info)}</div>
                    <div class="stat-label">Active Feeds</div>
                </div>
                <div class="stat-card feed-type-card" style="background: linear-gradient(135deg, #0066cc, #004499);">
                    <div class="stat-value" style="color: white;">{semantic_count}</div>
                    <div class="stat-label" style="color: white;">🧠 Semantic Feeds</div>
                </div>
                <div class="stat-card feed-type-card" style="background: linear-gradient(135deg, #28a745, #1e7e34);">
                    <div class="stat-value" style="color: white;">{keyword_count}</div>
                    <div class="stat-label" style="color: white;">🔍 Keyword Feeds</div>
                </div>
                <div class="stat-card feed-type-card" style="background: linear-gradient(135deg, #6c757d, #495057);">
                    <div class="stat-value" style="color: white;">{custom_count}</div>
                    <div class="stat-label" style="color: white;">⚙️ Custom Feeds</div>
                </div>
            </div>
        </div>
    """
    
    stats_cards = system_overview + jetstream_section + scoreboard_section + processing_section + profiler_section + feeds_section

    # Build feeds table
    feeds_table = f"""
    <table style="width: 100%; border-collapse: collapse; margin-top: 20px;">
        <tr style="background: #f8f9fa;">
            <th style="padding: 12px; border: 1px solid #ddd; text-align: left;">Feed Name</th>
            <th style="padding: 12px; border: 1px solid #ddd; text-align: left;">Type</th>
            <th style="padding: 12px; border: 1px solid #ddd; text-align: left;">Posts</th>
            <th style="padding: 12px; border: 1px solid #ddd; text-align: left;">Last Update</th>
        </tr>
    """
    
    for feed in feeds_info:
        feed_type = feed.get('type', 'unknown')
        if feed_type == 'semantic':
            type_display = '🧠 Semantic'
            type_color = '#0066cc'
        elif feed_type == 'keyword':
            type_display = '🔍 Keyword'
            type_color = '#28a745'
        else:
            type_display = '⚙️ Custom'
            type_color = '#6c757d'
        
        try:
            last_update = datetime.fromisoformat(feed.get('last_update', '')).strftime('%Y-%m-%d %H:%M:%S')
        except:
            last_update = feed.get('last_update', 'Unknown')
        
        feeds_table += f"""
        <tr>
            <td style="padding: 10px; border: 1px solid #ddd;">
                <a href="/web/feed/{feed['id']}">{html.escape(feed.get('name', ''))}</a>
            </td>
            <td style="padding: 10px; border: 1px solid #ddd; color: {type_color}; font-weight: bold;">
                {type_display}
            </td>
            <td style="padding: 10px; border: 1px solid #ddd;">{feed.get('post_count', 0):,}</td>
            <td style="padding: 10px; border: 1px solid #ddd;">{last_update}</td>
        </tr>
        """
    
    feeds_table += "</table>"
    
    status = "🟢 Running" if engine_stats.get('running', False) else "🔴 Stopped"
    
    content = f"""
        <h1>🗂️ Database System Statistics</h1>
        
        {stats_cards}
        
        <div class="stats-section">
            <h3>📋 Individual Feed Performance</h3>
            {feeds_table}
        </div>
        
        <div style="background: #f8f9fa; border: 1px solid #e9ecef; border-radius: 8px; padding: 20px; margin: 30px 0;">
            <h3 style="margin-top: 0; color: #495057;">📖 Understanding Your Stats</h3>
            
            <div style="display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 20px; margin-top: 15px;">
                <div>
                    <h4 style="color: #0066cc; margin-bottom: 10px;">🔍 Feed Types</h4>
                    <ul style="margin: 0; padding-left: 20px; color: #666;">
                        <li><strong>🧠 Semantic:</strong> Use AI models for content understanding</li>
                        <li><strong>🔍 Keyword:</strong> Use keyword matching algorithms</li>
                        <li><strong>⚙️ Custom:</strong> Use specialized custom logic</li>
                    </ul>
                </div>
                
                <div>
                    <h4 style="color: #0066cc; margin-bottom: 10px;">� Message Flow</h4>
                    <ul style="margin: 0; padding-left: 20px; color: #666;">
                        <li><strong>Raw Messages:</strong> All messages from JetStream</li>
                        <li><strong>Prefiltered:</strong> Low-quality messages filtered out</li>
                        <li><strong>Scoreboard:</strong> Posts tracking likes before processing</li>
                        <li><strong>Processed:</strong> Posts that made it through NLP analysis</li>
                    </ul>
                </div>
                
                <div>
                    <h4 style="color: #0066cc; margin-bottom: 10px;">⚡ Performance</h4>
                    <ul style="margin: 0; padding-left: 20px; color: #666;">
                        <li><strong>Cache Hit Rate:</strong> How often profiles are cached</li>
                        <li><strong>Processing Rate:</strong> Posts analyzed per second</li>
                        <li><strong>Queue Size:</strong> Backlog of posts waiting</li>
                        <li><strong>Pass Rate:</strong> % of messages passing prefilter</li>
                    </ul>
                </div>
            </div>
        </div>
        
        <div class="refresh-note">
            📱 Statistics captured at page load time. Refresh to see latest updates. 
            Runtime: {runtime_days:.1f} days ({runtime_hours:.1f} hours)
        </div>
    """
    
    return generate_base_template("Statistics - Database Feed Generator", content)

def generate_all_feeds_page(feeds_info: list) -> str:
    """Generate a page with selectable feeds and their recent posts"""
    
    feed_options = ""
    for feed in feeds_info:
        feed_options += f'<option value="{feed["id"]}">{html.escape(feed["name"])} ({feed.get("post_count", 0)} posts)</option>'
    
    content = f"""
        <h1>All Feeds Browser</h1>
        
        <div class="feed-selector">
            <label for="feedSelect">Select a feed to view:</label>
            <select id="feedSelect" onchange="loadFeed()">
                <option value="">-- Choose a feed --</option>
                {feed_options}
            </select>
            <button onclick="loadFeed()" style="padding: 8px 15px; background: #0066cc; color: white; border: none; border-radius: 4px; cursor: pointer;">Load Feed</button>
        </div>
        
        <div id="feedContent">
            <p>Select a feed above to view its recent posts.</p>
        </div>
        
        <script>
            function loadFeed() {{
                const select = document.getElementById('feedSelect');
                const feedId = select.value;
                if (feedId) {{
                    window.location.href = '/web/feed/' + feedId;
                }}
            }}
        </script>
    """
    
    return generate_base_template("All Feeds - Database Feed Generator", content)

class DatabaseFeedAPI:
    """
    Database-enabled feed API with proper cursor pagination
    """
    
    def __init__(self, feed_engine, config=None):
        self.feed_engine = feed_engine
        self.config = config or feed_engine.config  # Get config from feed_engine if not provided
        self.app = web.Application()
        self._setup_routes()
        self._setup_cors()
    
    def _setup_cors(self):
        """Setup CORS for cross-origin requests"""
        cors = aiohttp_cors.setup(self.app, defaults={
            "*": aiohttp_cors.ResourceOptions(
                allow_credentials=True,
                expose_headers="*",
                allow_headers="*",
                allow_methods="*"
            )
        })
        
        # Add CORS to all routes
        for route in list(self.app.router.routes()):
            cors.add(route)
    
    def _setup_routes(self):
        """Setup API routes"""
        # Root route
        self.app.router.add_get('/', self.root_endpoint)
        
        # Core feed routes
        self.app.router.add_get('/feeds', self.list_feeds)
        self.app.router.add_get('/feeds/{feed_id}', self.get_feed)
        self.app.router.add_get('/feeds/{feed_id}/posts', self.get_feed_posts)
        
        # Bluesky-compatible routes
        self.app.router.add_get('/.well-known/did.json', self.get_did_document)
        self.app.router.add_get('/xrpc/app.bsky.feed.describeFeedGenerator', self.describe_feed_generator)
        self.app.router.add_get('/xrpc/app.bsky.feed.getFeedSkeleton', self.get_feed_skeleton)
        
        # Monitoring routes  
        self.app.router.add_get('/health', self.health_check)
        self.app.router.add_get('/metrics', self.metrics)
        self.app.router.add_get('/stats', self.detailed_stats)
        
        # Debug routes
        self.app.router.add_get('/debug/feeds', self.debug_feeds)
        
        # Web UI routes
        self.app.router.add_get('/web', self.web_home)
        self.app.router.add_get('/web/feeds', self.web_all_feeds)
        self.app.router.add_get('/web/stats', self.web_stats)
        self.app.router.add_get('/web/feed/{feed_id}', self.web_feed_page)
    
    async def root_endpoint(self, request: web_request.Request) -> Response:
        """Root endpoint that returns basic API information"""
        hostname = request.host
        return web.json_response({
            'service': 'Database-Enabled Bluesky Feed Generator',
            'version': '1.0.0',
            'timestamp': datetime.utcnow().isoformat(),
            'endpoints': {
                'feeds': f'http://{hostname}/feeds',
                'web_ui': f'http://{hostname}/web',
                'health': f'http://{hostname}/health',
                'stats': f'http://{hostname}/stats',
                'bluesky_did': f'http://{hostname}/.well-known/did.json'
            },
            'description': 'REST API for database-enabled Bluesky feed generation with cursor pagination'
        })
    
    async def health_check(self, request: web_request.Request) -> Response:
        """Health check endpoint"""
        try:
            # Try to import database to check if it's available
            from database import db
            db_status = "connected" if not db.is_closed() else "disconnected"
        except ImportError:
            db_status = "unavailable"
        
        return web.json_response({
            'status': 'healthy',
            'timestamp': datetime.utcnow().isoformat(),
            'database': db_status,
            'engine_running': self.feed_engine.running if hasattr(self.feed_engine, 'running') else False
        })
    
    async def get_did_document(self, request: web_request.Request) -> Response:
        """Return DID document for Bluesky feed discovery"""
        hostname = request.host
        service_did = self.config.api.service_did
        
        # Validate that service DID ends with hostname (as per Bluesky recommendations)
        if not service_did.endswith(hostname):
            return web.json_response({'error': 'Service DID does not match hostname'}, status=404)
        
        return web.json_response({
            '@context': ['https://www.w3.org/ns/did/v1'],
            'id': service_did,
            'service': [
                {
                    'id': '#bsky_fg',
                    'type': 'BskyFeedGenerator',
                    'serviceEndpoint': f'https://{hostname}'
                }
            ]
        })
    
    async def describe_feed_generator(self, request: web_request.Request) -> Response:
        """Describe available feeds for Bluesky"""
        try:
            feeds_info = self.feed_engine.get_feed_list()
            service_did = self.config.api.service_did
            publisher_did = self.config.api.publisher_did
            
            feeds = []
            for feed in feeds_info:
                # Use publisher DID for feed URIs (the account that will publish the feeds)
                feed_uri = f"at://{publisher_did}/app.bsky.feed.generator/{feed['id']}"
                feeds.append({'uri': feed_uri})
            
            return web.json_response({
                'encoding': 'application/json',
                'body': {
                    'did': service_did,  # Service DID identifies the feed generator service
                    'feeds': feeds
                }
            })
        except Exception as e:
            logger.error(f"Error describing feed generator: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def get_feed_skeleton(self, request: web_request.Request) -> Response:
        """Get feed skeleton with cursor pagination for Bluesky"""
        try:
            feed_uri = request.query.get('feed')
            cursor = request.query.get('cursor')
            limit = int(request.query.get('limit', 20))
            
            # Extract user ID from request headers (if available)
            user_id = request.headers.get('X-User-ID') or request.query.get('user_id')
            
            # Handle language preferences (Accept-Language header)
            accept_language = request.headers.get('Accept-Language', '')
            languages = []
            if accept_language:
                # Parse BCP-47 language codes from Accept-Language header
                for lang_part in accept_language.split(','):
                    lang_code = lang_part.strip().split(';')[0].strip()
                    if lang_code:
                        languages.append(lang_code)
            
            if not feed_uri:
                return web.json_response({'error': 'Missing feed parameter'}, status=400)
            
            # Extract feed ID from URI
            # Format: at://did:web:hostname/app.bsky.feed.generator/feed_id
            feed_id = feed_uri.split('/')[-1]
            
            # Handle feed aliases for published feeds
            feed_aliases = {
                'bskytest': 'positive-vibes'  # Map published "bskytest" to actual "positive-vibes" feed
            }
            actual_feed_id = feed_aliases.get(feed_id, feed_id)
            
            # Get posts with cursor pagination
            # For Bluesky feed skeleton, default to score-based sorting unless specified
            sort_by_score = request.query.get('sort', 'score').lower() == 'score'
            posts, next_cursor = await self._get_feed_posts_with_cursor(actual_feed_id, cursor, limit, user_id, sort_by_score, languages)
            
            # Convert to Bluesky feed skeleton format
            feed_items = []
            for post in posts:
                feed_items.append({
                    "post": post['uri']
                })
            
            response = {
                "feed": feed_items
            }
            
            if next_cursor:
                response['cursor'] = next_cursor
            
            # Set Content-Language header if language filtering was applied
            if languages:
                response_headers = {'Content-Language': ','.join(languages)}
                return web.json_response(response, headers=response_headers)
            
            return web.json_response(response)
            
        except ValueError:
            return web.json_response({'error': 'Invalid limit parameter'}, status=400)
        except Exception as e:
            logger.error(f"Error getting feed skeleton: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def _get_feed_posts_with_cursor(self, feed_id: str, cursor: Optional[str], limit: int, user_id: Optional[str] = None, sort_by_score: bool = False, languages: Optional[List[str]] = None) -> tuple:
        """Get posts with cursor pagination from database"""
        try:
            from database import Post, FeedPost as DBFeedPost, db
            
            # Parse cursor if provided
            cursor_data = None
            if cursor:
                cursor_data = parse_feed_cursor(cursor)
                # Validate that the cursor belongs to this user (if user_id provided)
                if user_id and cursor_data and cursor_data.get('user_id') != user_id:
                    logger.warning(f"Cursor user mismatch: expected {user_id}, got {cursor_data.get('user_id')}")
                    cursor_data = None  # Ignore invalid cursor
            
            # Build query by starting from FeedPost to get the score and added_at directly
            query = (DBFeedPost
                    .select(
                        DBFeedPost.score,
                        DBFeedPost.added_at,
                        Post.id,
                        Post.uri, 
                        Post.cid, 
                        Post.author_did, 
                        Post.text,
                        Post.created_at, 
                        Post.indexed_at,
                        Post.metadata
                    )
                    .join(Post)
                    .where(DBFeedPost.feed_id == feed_id))
            
            # Apply sorting based on the sort_by_score parameter
            if sort_by_score:
                query = query.order_by(DBFeedPost.score.desc(), Post.created_at.desc())
            else:
                query = query.order_by(Post.created_at.desc())
                
            query = query.limit(limit + 1)  # Get one extra to check if there are more
            
            # Apply cursor filter if provided
            if cursor_data:
                cursor_indexed_at = cursor_data.get('indexed_at')
                cursor_cid = cursor_data.get('cid')
                
                if cursor_indexed_at:
                    if sort_by_score:
                        cursor_score = cursor_data.get('score', 0)
                        # When sorting by score, indexed_at refers to added_at
                        if cursor_cid:
                            # Use both score and CID for precise cursor positioning
                            query = query.where(
                                (DBFeedPost.score < cursor_score) |
                                ((DBFeedPost.score == cursor_score) & (DBFeedPost.added_at < cursor_indexed_at)) |
                                ((DBFeedPost.score == cursor_score) & (DBFeedPost.added_at == cursor_indexed_at) & (Post.cid < cursor_cid))
                            )
                        else:
                            query = query.where(
                                (DBFeedPost.score < cursor_score) |
                                ((DBFeedPost.score == cursor_score) & (DBFeedPost.added_at < cursor_indexed_at))
                            )
                    else:
                        # When sorting chronologically, indexed_at refers to created_at
                        if cursor_cid:
                            # Use both timestamp and CID for precise cursor positioning
                            query = query.where(
                                (Post.created_at < cursor_indexed_at) |
                                ((Post.created_at == cursor_indexed_at) & (Post.cid < cursor_cid))
                            )
                        else:
                            query = query.where(Post.created_at < cursor_indexed_at)
            
            # Execute query
            results = list(query)
            
            # Check if there are more results
            has_more = len(results) > limit
            if has_more:
                results = results[:limit]
            
            # Convert to response format
            posts = []
            for result in results:
                # Extract metadata fields if available
                like_count = 0
                profile_data = None
                if result.post.metadata and isinstance(result.post.metadata, dict):
                    like_count = result.post.metadata.get('like_count', 0)
                    profile_data = result.post.metadata.get('profile')
                
                post_dict = {
                    'uri': result.post.uri,
                    'cid': result.post.cid,
                    'text': result.post.text,
                    'author': result.post.author_did,
                    'created_at': result.post.created_at.isoformat(),
                    'indexed_at': result.post.indexed_at.isoformat(),
                    'score': result.score,
                    'like_count': like_count
                }
                
                # Include profile data if available
                if profile_data:
                    post_dict['profile'] = profile_data
                
                posts.append(post_dict)
            
            # Generate next cursor if there are more results
            next_cursor = None
            if has_more and results:
                last_result = results[-1]
                # Use CID for better cursor uniqueness (as recommended by Bluesky)
                last_cid = last_result.post.cid
                
                if user_id:
                    next_cursor = create_user_feed_cursor(
                        post_id=last_result.post.id,
                        indexed_at=last_result.added_at,
                        score=last_result.score,
                        user_id=user_id,
                        cid=last_cid
                    )
                else:
                    next_cursor = create_feed_cursor(
                        post_id=last_result.post.id,
                        indexed_at=last_result.added_at,
                        score=last_result.score,
                        cid=last_cid
                    )
            
            return posts, next_cursor
            
        except ImportError:
            # Fallback to memory-based feeds
            posts = self.feed_engine.get_feed(feed_id, limit)
            # Extract like_count from metadata for memory-based feeds
            for post in posts:
                if 'metadata' in post and isinstance(post['metadata'], dict):
                    post['like_count'] = post['metadata'].get('like_count', 0)
                else:
                    post['like_count'] = 0
            return posts, None
        except Exception as e:
            logger.error(f"Error getting posts with cursor: {e}")
            return [], None
    
    async def list_feeds(self, request: web_request.Request) -> Response:
        """List all available feeds"""
        try:
            feeds = self.feed_engine.get_feed_list()
            return web.json_response({
                'feeds': feeds,
                'count': len(feeds)
            })
        except Exception as e:
            logger.error(f"Error listing feeds: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def get_feed(self, request: web_request.Request) -> Response:
        """Get feed metadata"""
        try:
            feed_id = request.match_info['feed_id']
            feeds = self.feed_engine.get_feed_list()
            
            feed_info = next((f for f in feeds if f['id'] == feed_id), None)
            if not feed_info:
                return web.json_response({'error': 'Feed not found'}, status=404)
            
            return web.json_response(feed_info)
            
        except Exception as e:
            logger.error(f"Error getting feed: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def get_feed_posts(self, request: web_request.Request) -> Response:
        """Get feed posts with cursor pagination"""
        try:
            feed_id = request.match_info['feed_id']
            cursor = request.query.get('cursor')
            limit = int(request.query.get('limit', 50))
            
            # Extract user ID from request headers (if available)
            user_id = request.headers.get('X-User-ID') or request.query.get('user_id')
            
            # Check for sort parameter - default to score for API consistency
            sort_by_score = request.query.get('sort', 'score').lower() == 'score'
            
            posts, next_cursor = await self._get_feed_posts_with_cursor(feed_id, cursor, limit, user_id, sort_by_score)
            
            response = {
                'posts': posts,
                'count': len(posts)
            }
            
            if next_cursor:
                response['cursor'] = next_cursor
            
            return web.json_response(response)
            
        except ValueError:
            return web.json_response({'error': 'Invalid limit parameter'}, status=400)
        except Exception as e:
            logger.error(f"Error getting feed posts: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def detailed_stats(self, request: web_request.Request) -> Response:
        """Get detailed engine statistics"""
        try:
            stats = self.feed_engine.get_engine_stats()
            
            # Add database statistics if available
            try:
                from database import Post, FeedPost as DBFeedPost, db
                
                with db.atomic():
                    total_posts = Post.select().count()
                    total_feed_posts = DBFeedPost.select().count()
                    
                stats['database'] = {
                    'total_posts': total_posts,
                    'total_feed_memberships': total_feed_posts,
                    'status': 'connected'
                }
            except ImportError:
                stats['database'] = {'status': 'unavailable'}
            except Exception as e:
                stats['database'] = {'status': 'error', 'error': str(e)}
            
            return web.json_response(stats)
            
        except Exception as e:
            logger.error(f"Error getting stats: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def metrics(self, request: web_request.Request) -> Response:
        """Basic metrics endpoint"""
        try:
            stats = self.feed_engine.get_engine_stats()
            return web.json_response(stats)
        except Exception as e:
            logger.error(f"Error getting metrics: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def debug_feeds(self, request: web_request.Request) -> Response:
        """Debug endpoint to inspect feed configurations"""
        try:
            debug_info = []
            feeds = self.feed_engine.get_feed_list()
            
            for feed in feeds:
                info = {
                    'id': feed.get('id'),
                    'name': feed.get('name'),
                    'description': feed.get('description'),
                    'type': feed.get('type', 'unknown'),
                    'posts_count': feed.get('post_count', 0),
                    'last_update': feed.get('last_update')
                }
                debug_info.append(info)
            
            return web.json_response({
                'feeds': debug_info,
                'count': len(debug_info),
                'engine_stats': self.feed_engine.get_engine_stats(),
                'timestamp': datetime.utcnow().isoformat()
            })
        except Exception as e:
            logger.error(f"Error in debug endpoint: {e}")
            return web.json_response({'error': 'Internal server error'}, status=500)
    
    async def web_home(self, request: web_request.Request) -> Response:
        """Web UI home page"""
        try:
            feeds_info = self.feed_engine.get_feed_list()
            content = generate_home_page(feeds_info)
            return web.Response(text=content, content_type='text/html')
        except Exception as e:
            logger.error(f"Error rendering home page: {e}")
            return web.Response(text="<html><body><h1>Error loading home page</h1></body></html>", status=500, content_type='text/html')

    async def web_all_feeds(self, request: web_request.Request) -> Response:
        """Web UI all feeds page"""
        try:
            feeds_info = self.feed_engine.get_feed_list()
            content = generate_all_feeds_page(feeds_info)
            return web.Response(text=content, content_type='text/html')
        except Exception as e:
            logger.error(f"Error rendering all feeds page: {e}")
            return web.Response(text="<html><body><h1>Error loading feeds page</h1></body></html>", status=500, content_type='text/html')
    
    async def web_stats(self, request: web_request.Request) -> Response:
        """Web UI statistics page"""
        try:
            engine_stats = self.feed_engine.get_engine_stats()
            feeds_info = self.feed_engine.get_feed_list()
            content = generate_stats_page(engine_stats, feeds_info)
            return web.Response(text=content, content_type='text/html')
        except Exception as e:
            logger.error(f"Error rendering stats page: {e}")
            return web.Response(text="<html><body><h1>Error loading stats page</h1></body></html>", status=500, content_type='text/html')
    
    async def web_feed_page(self, request: web_request.Request) -> Response:
        """Web UI specific feed page"""
        try:
            feed_id = request.match_info['feed_id']
            limit = 100  # For web UI, we show a fixed limit
            
            # Extract user ID from request headers (if available)
            user_id = request.headers.get('X-User-ID') or request.query.get('user_id')
            
            # Check for sort parameter - default to chronological (newest first)
            sort_by_score = request.query.get('sort', 'chronological').lower() == 'score'
            
            posts, _ = await self._get_feed_posts_with_cursor(feed_id, None, limit, user_id, sort_by_score)
            feeds_info = self.feed_engine.get_feed_list()
            feed_info = next((f for f in feeds_info if f['id'] == feed_id), None)
            
            if not feed_info:
                return web.Response(text="<html><body><h1>Feed not found</h1></body></html>", status=404, content_type='text/html')
            
            content = generate_feed_page(feed_info, posts, sort_by_score)
            return web.Response(text=content, content_type='text/html')
        except Exception as e:
            logger.error(f"Error rendering feed page {request.match_info.get('feed_id', 'unknown')}: {e}")
            return web.Response(text="<html><body><h1>Error loading feed page</h1></body></html>", status=500, content_type='text/html')


def create_database_feed_api(feed_engine, config=None):
    """Create and return a database-enabled feed API"""
    return DatabaseFeedAPI(feed_engine, config)
