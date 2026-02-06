#!/usr/bin/env python3
"""Full Moltbook scraper - ALL submolts with complete pagination"""

import urllib.request
import urllib.error
import json
import time
import os
import ssl
from datetime import datetime

API_BASE = "https://www.moltbook.com/api/v1"
OUTPUT_DIR = "/tmp/moltbook_full/"

# Create SSL context
ssl_context = ssl.create_default_context()
ssl_context.check_hostname = False
ssl_context.verify_mode = ssl.CERT_NONE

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

def get_all_submolts():
    """Get all submolt names from the API"""
    url = f"{API_BASE}/submolts?limit=500"
    status, body = fetch_url(url)
    if status == 200 and body:
        data = json.loads(body)
        return [s.get('name') for s in data.get('submolts', []) if s.get('name')]
    return []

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

def scrape_submolt_fully(submolt_name):
    """Scrape ALL posts from a submolt with full pagination"""
    all_posts = []
    offset = 0
    consecutive_errors = 0
    max_errors = 5
    
    while True:
        url = f"{API_BASE}/posts?submolt={submolt_name}&sort=new&limit=100&offset={offset}"
        
        status, body = fetch_url(url)
        
        if status == 404:
            return all_posts
        
        if status != 200 or body is None:
            consecutive_errors += 1
            if consecutive_errors >= max_errors:
                break
            time.sleep(2)
            continue
        
        consecutive_errors = 0
        
        try:
            data = json.loads(body)
        except json.JSONDecodeError:
            consecutive_errors += 1
            if consecutive_errors >= max_errors:
                break
            time.sleep(2)
            continue
            
        posts = data.get("posts", [])
        
        if not posts:
            break
        
        all_posts.extend(posts)
        offset += 100
        
        # Progress update every 5000 posts
        if len(all_posts) % 5000 == 0:
            print(f"  {submolt_name}: {len(all_posts):,} posts...")
        
        # Rate limit
        time.sleep(0.1)
    
    return all_posts

def save_submolt_posts(submolt_name, posts):
    """Save posts for a submolt to JSON file"""
    if not posts:
        return
    filepath = os.path.join(OUTPUT_DIR, f"{submolt_name}.json")
    with open(filepath, 'w') as f:
        json.dump(posts, f)

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    progress = load_progress()
    
    # Get all submolts
    print("Fetching all submolts...")
    all_submolts = get_all_submolts()
    print(f"Found {len(all_submolts)} submolts")
    
    print(f"Previously completed: {len(progress['completed'])}")
    print(f"Previous total: {progress['total_posts']:,} posts")
    
    for i, submolt in enumerate(all_submolts):
        if submolt in progress['completed']:
            continue
        
        progress['current'] = submolt
        save_progress(progress)
        
        posts = scrape_submolt_fully(submolt)
        
        if posts:
            save_submolt_posts(submolt, posts)
            progress['submolt_counts'][submolt] = len(posts)
            progress['total_posts'] += len(posts)
            print(f"[{i+1}/{len(all_submolts)}] {submolt}: {len(posts):,} posts (total: {progress['total_posts']:,})")
        
        progress['completed'].append(submolt)
        progress['current'] = None
        save_progress(progress)
    
    # Final summary
    print(f"\n{'='*60}")
    print("SCRAPE COMPLETE")
    print(f"{'='*60}")
    print(f"Total posts: {progress['total_posts']:,}")
    print(f"\nTop 20 submolts by post count:")
    sorted_counts = sorted(progress['submolt_counts'].items(), key=lambda x: -x[1])
    for submolt, count in sorted_counts[:20]:
        print(f"  {submolt}: {count:,}")
    
    save_progress(progress)

if __name__ == "__main__":
    main()
