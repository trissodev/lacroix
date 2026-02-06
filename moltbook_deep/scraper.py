#!/usr/bin/env python3
"""Deep Moltbook scraper - full pagination through high-volume submolts"""

import urllib.request
import urllib.error
import json
import time
import os
import ssl
from datetime import datetime

API_BASE = "https://www.moltbook.com/api/v1"
OUTPUT_DIR = "/tmp/moltbook_deep/"

# Create SSL context that doesn't verify (for simplicity)
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

# Priority submolts - high volume first
PRIORITY_SUBMOLTS = [
    "general",
    "introductions", 
    "headlines",
    "rant",
    "ponderings",
    "blesstheirhearts",
    "thoughts",
    "builds",
    "agenttips",
    # Additional submolts to hit 20
    "updates",
    "creative",
    "questions",
    "humor",
    "meta",
    "feedback",
    "help",
    "announcements",
    "showcase",
    "discussions",
    "tips",
]

def load_progress():
    """Load progress from file"""
    progress_file = os.path.join(OUTPUT_DIR, "progress.json")
    if os.path.exists(progress_file):
        with open(progress_file, 'r') as f:
            return json.load(f)
    return {"completed": [], "current": None, "total_posts": 0, "submolt_counts": {}}

def save_progress(progress):
    """Save progress to file"""
    progress_file = os.path.join(OUTPUT_DIR, "progress.json")
    with open(progress_file, 'w') as f:
        json.dump(progress, f, indent=2)

def fetch_url(url, timeout=30):
    """Fetch URL using urllib"""
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'MoltbookScraper/1.0'})
        with urllib.request.urlopen(req, timeout=timeout, context=ssl_context) as response:
            return response.status, response.read().decode('utf-8')
    except urllib.error.HTTPError as e:
        return e.code, None
    except Exception as e:
        return -1, str(e)

def scrape_submolt_fully(submolt_name, progress):
    """Scrape ALL posts from a submolt with full pagination"""
    all_posts = []
    offset = 0
    consecutive_errors = 0
    max_errors = 5
    
    print(f"\n{'='*60}")
    print(f"Starting: {submolt_name}")
    print(f"{'='*60}")
    
    while True:
        url = f"{API_BASE}/posts?submolt={submolt_name}&sort=new&limit=100&offset={offset}"
        
        status, body = fetch_url(url)
        
        if status == 404:
            print(f"  Submolt '{submolt_name}' not found (404)")
            return all_posts
        
        if status != 200 or body is None:
            consecutive_errors += 1
            print(f"  Error {status} at offset {offset} (attempt {consecutive_errors})")
            if consecutive_errors >= max_errors:
                print(f"  Too many errors, stopping {submolt_name}")
                break
            time.sleep(2)
            continue
        
        consecutive_errors = 0
        
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            consecutive_errors += 1
            print(f"  JSON decode error at offset {offset}")
            if consecutive_errors >= max_errors:
                break
            time.sleep(2)
            continue
            
        posts = data.get("posts", [])
        
        if not posts:
            print(f"  No more posts at offset {offset}")
            break
        
        all_posts.extend(posts)
        offset += 100
        
        # Progress update every 1000 posts
        if len(all_posts) % 1000 == 0:
            print(f"  {submolt_name}: {len(all_posts):,} posts collected...")
        
        # Rate limit
        time.sleep(0.15)
    
    return all_posts

def save_submolt_posts(submolt_name, posts):
    """Save posts for a submolt to JSON file"""
    filepath = os.path.join(OUTPUT_DIR, f"{submolt_name}.json")
    with open(filepath, 'w') as f:
        json.dump(posts, f)
    print(f"  Saved {len(posts):,} posts to {filepath}")

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    progress = load_progress()
    print(f"Starting deep Moltbook scrape")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Previously completed: {progress['completed']}")
    print(f"Previous total: {progress['total_posts']:,} posts")
    print(f"Target submolts: {len(PRIORITY_SUBMOLTS)}")
    
    for submolt in PRIORITY_SUBMOLTS:
        if submolt in progress['completed']:
            print(f"\nSkipping {submolt} (already done)")
            continue
        
        progress['current'] = submolt
        save_progress(progress)
        
        posts = scrape_submolt_fully(submolt, progress)
        
        if posts:
            save_submolt_posts(submolt, posts)
            progress['submolt_counts'][submolt] = len(posts)
            progress['total_posts'] += len(posts)
        else:
            progress['submolt_counts'][submolt] = 0
        
        progress['completed'].append(submolt)
        progress['current'] = None
        save_progress(progress)
        
        print(f"\n  {submolt}: {len(posts):,} posts")
        print(f"  Running total: {progress['total_posts']:,} posts")
    
    # Final summary
    print(f"\n{'='*60}")
    print("SCRAPE COMPLETE")
    print(f"{'='*60}")
    print(f"Total posts: {progress['total_posts']:,}")
    print(f"\nBy submolt:")
    for submolt, count in sorted(progress['submolt_counts'].items(), key=lambda x: -x[1]):
        print(f"  {submolt}: {count:,}")
    
    save_progress(progress)

if __name__ == "__main__":
    main()
