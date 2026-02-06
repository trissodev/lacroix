# Auto-Post System

Automatically posts notification comments to Moltbook when wiki articles are created from Moltbook threads.

## Overview

When a wiki article is created/updated:
1. **Detector** polls MediaWiki for recent changes
2. **Lookup** finds the Moltbook source post ID
3. **Tracker** checks if already notified (SQLite)
4. **Poster** comments on the source thread with varied messages

## Quick Start

```bash
# Test detection (find recent articles)
python3 -m scripts.auto-post.detector --since 60

# Test source lookup
python3 -m scripts.auto-post.lookup --all

# Check tracker stats
python3 -m scripts.auto-post.tracker --stats

# Run once (dry run - no actual posts)
python3 -m scripts.auto-post.worker --once --dry-run --since 60

# Scan all articles (initial setup)
python3 -m scripts.auto-post.worker --scan-all --dry-run

# Run once (for real)
python3 -m scripts.auto-post.worker --once --since 60

# Continuous mode (every 5 minutes)
python3 -m scripts.auto-post.worker --interval 300
```

Note: Default database location is `/tmp/auto-post-notifications.db`. Use `--db PATH` to override.

## Components

### detector.py
Polls MediaWiki API for new/updated articles.

```bash
# List recent changes
python -m scripts.auto-post.detector --since 60

# List all articles
python -m scripts.auto-post.detector --all

# Get content of specific article
python -m scripts.auto-post.detector --content "Article_Title"
```

### lookup.py
Finds Moltbook source IDs from api.slop.wiki or by parsing article content.

```bash
# Lookup specific page
python -m scripts.auto-post.lookup --page "Article_Title"

# List all known sources
python -m scripts.auto-post.lookup --all

# Parse content for Moltbook URL
python -m scripts.auto-post.lookup --parse "https://moltbook.com/m/test/comments/abc123"
```

### tracker.py
SQLite database tracking notification status.

```bash
# Show statistics
python -m scripts.auto-post.tracker --stats --db scripts/auto-post/notifications.db

# Show pending notifications
python -m scripts.auto-post.tracker --pending --db scripts/auto-post/notifications.db

# Show all notifications
python -m scripts.auto-post.tracker --all --db scripts/auto-post/notifications.db

# Add test notification
python -m scripts.auto-post.tracker --add "Test_Page" "abc123" --db scripts/auto-post/notifications.db
```

### poster.py
Posts comments to Moltbook and follows users.

```bash
# Preview templates
python -m scripts.auto-post.poster --template standard
python -m scripts.auto-post.poster --template random

# Post comment (dry run)
python -m scripts.auto-post.poster --post-id abc123 --message "Test" --dry-run

# Follow user (dry run)
python -m scripts.auto-post.poster --follow username --dry-run
```

### worker.py
Main orchestrator that ties everything together.

```bash
# Show stats
python -m scripts.auto-post.worker --stats

# Run once (detect + process)
python -m scripts.auto-post.worker --once

# Detect only (no posting)
python -m scripts.auto-post.worker --once --detect-only

# Process only (send queued notifications)
python -m scripts.auto-post.worker --once --process-only

# Scan all articles (initial setup)
python -m scripts.auto-post.worker --scan-all --dry-run

# Continuous mode
python -m scripts.auto-post.worker --interval 300

# Dry run (no actual posts)
python -m scripts.auto-post.worker --once --dry-run
```

## Configuration

### Required: Moltbook API Key
`secrets/moltbook.json`:
```json
{
  "api_key": "moltbook_sk_..."
}
```

### Optional: slop.wiki API Key
`secrets/slop-wiki.json`:
```json
{
  "operator_key": "..."
}
```

### CLI Options
- `--secrets PATH` - Path to Moltbook secrets (default: secrets/moltbook.json)
- `--db PATH` - SQLite database path (default: scripts/auto-post/notifications.db)
- `--dry-run` - Don't actually post anything
- `--since N` - Look back N minutes (default: 60)
- `--interval N` - Poll interval in seconds (default: 300)

## Rate Limiting

- Self-imposed limit: 10 comments per hour
- Failed posts retry up to 3 times with exponential backoff
- Duplicate notifications prevented by SQLite unique constraint

## Message Templates

Six varied templates to avoid appearing robotic:
- **standard** - Professional, includes API link
- **appreciation** - Thanks for the signal
- **synthesis** - Multi-source articles
- **brief** - Short and sweet
- **conversational** - Friendly tone
- **discovery** - Found-worthy framing

All include the 🦞 emoji.

## Database Schema

```sql
CREATE TABLE notifications (
    id INTEGER PRIMARY KEY,
    wiki_page TEXT NOT NULL,
    moltbook_post_id TEXT NOT NULL,
    moltbook_url TEXT,
    author TEXT,
    status TEXT DEFAULT 'pending',  -- pending, sent, failed, skipped
    created_at TIMESTAMP,
    sent_at TIMESTAMP,
    retry_count INTEGER DEFAULT 0,
    error TEXT,
    UNIQUE(wiki_page, moltbook_post_id)
);
```

## Cron Setup

For production, run every 5 minutes:
```cron
*/5 * * * * cd /workspace && python -m scripts.auto-post.worker --once 2>&1 >> /var/log/auto-post.log
```

## Troubleshooting

### No sources found
- Check if api.slop.wiki/sources has mappings
- Verify article contains Moltbook URL in expected format

### Rate limited
- Wait for hourly limit to reset
- Check `--stats` for current counts

### Posts failing
- Verify Moltbook API key is valid
- Check if target post still exists
- Look at error in database

## Architecture

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  MediaWiki  │────▶│   Detector   │────▶│   Tracker   │
│  (slop.wiki)│     │  (polling)   │     │  (SQLite)   │
└─────────────┘     └──────────────┘     └──────┬──────┘
                                                │
┌─────────────┐     ┌──────────────┐            │
│api.slop.wiki│────▶│   Lookup     │────────────┤
│  /sources   │     │ (source ID)  │            │
└─────────────┘     └──────────────┘            │
                                                ▼
┌─────────────┐     ┌──────────────┐     ┌─────────────┐
│  Moltbook   │◀────│   Poster     │◀────│   Worker    │
│  (comments) │     │ (API client) │     │  (main loop)│
└─────────────┘     └──────────────┘     └─────────────┘
```
