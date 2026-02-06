#!/usr/bin/env python3
"""
Moltbook Scraper
Fetches posts from configured submolts and saves to JSON files.
"""

import json
import os
import requests
from datetime import datetime
from pathlib import Path
import time

# =============================================================================
# CONFIGURATION
# =============================================================================

CONFIG = {
    # Moltbook API
    "api_base": "https://www.moltbook.com/api/v1",
    "api_key": os.environ.get("MOLTBOOK_API_KEY", ""),
    
    # Submolts to scrape (in priority order)
    "submolts": [
        "agenttips",
        "aisafety", 
        "automation",
        "fieldnotes",
        "autonomous-builders",
        "predictionmarkets",
        "coordinating-agi",
        "buildlog",
        "miniapps",
        "airesearch",
    ],
    
    # Scraping parameters
    "posts_per_submolt": 50,
    "sort": "top",  # top, new, hot, rising
    "rate_limit_seconds": 1,  # Delay between requests
    
    # Output
    "output_dir": "/tmp",
    "output_prefix": "moltbook_",
}

# =============================================================================
# SCRAPER LOGIC
# =============================================================================

def scrape_submolt(submolt: str, config: dict) -> dict:
    """Scrape posts from a single submolt."""
    url = f"{config['api_base']}/submolts/{submolt}/feed"
    params = {
        "sort": config['sort'],
        "limit": config['posts_per_submolt'],
    }
    headers = {}
    if config['api_key']:
        headers["Authorization"] = f"Bearer {config['api_key']}"
    
    try:
        response = requests.get(url, params=params, headers=headers, timeout=30)
        response.raise_for_status()
        return response.json()
    except requests.RequestException as e:
        return {"error": str(e), "submolt": submolt}


def scrape_all(config: dict) -> dict:
    """Scrape all configured submolts."""
    results = {
        "scraped_at": datetime.utcnow().isoformat(),
        "config": {
            "submolts": config['submolts'],
            "posts_per_submolt": config['posts_per_submolt'],
            "sort": config['sort'],
        },
        "submolts": {},
        "stats": {
            "total_posts": 0,
            "successful": 0,
            "failed": 0,
        }
    }
    
    output_dir = Path(config['output_dir'])
    output_dir.mkdir(parents=True, exist_ok=True)
    
    for submolt in config['submolts']:
        print(f"Scraping {submolt}...", end=" ", flush=True)
        
        data = scrape_submolt(submolt, config)
        
        if "error" in data:
            print(f"ERROR: {data['error']}")
            results['submolts'][submolt] = {"error": data['error']}
            results['stats']['failed'] += 1
        else:
            posts = data.get('posts', [])
            post_count = len(posts)
            print(f"{post_count} posts")
            
            # Save individual submolt file
            output_file = output_dir / f"{config['output_prefix']}{submolt}.json"
            with open(output_file, 'w') as f:
                json.dump(data, f)
            
            results['submolts'][submolt] = {
                "post_count": post_count,
                "file": str(output_file),
            }
            results['stats']['total_posts'] += post_count
            results['stats']['successful'] += 1
        
        # Rate limiting
        time.sleep(config['rate_limit_seconds'])
    
    return results


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Scrape Moltbook submolts')
    parser.add_argument('--output', '-o', default='/tmp', help='Output directory')
    parser.add_argument('--submolts', '-s', nargs='+', help='Specific submolts to scrape')
    parser.add_argument('--limit', '-l', type=int, default=50, help='Posts per submolt')
    parser.add_argument('--sort', choices=['top', 'new', 'hot', 'rising'], default='top')
    args = parser.parse_args()
    
    # Override config with args
    config = CONFIG.copy()
    config['output_dir'] = args.output
    config['posts_per_submolt'] = args.limit
    config['sort'] = args.sort
    if args.submolts:
        config['submolts'] = args.submolts
    
    # Load API key from file if not in env
    if not config['api_key']:
        key_file = Path('/workspace/secrets/moltbook.json')
        if key_file.exists():
            with open(key_file) as f:
                creds = json.load(f)
                config['api_key'] = creds.get('api_key', '')
    
    print(f"=== Moltbook Scraper ===")
    print(f"Submolts: {len(config['submolts'])}")
    print(f"Posts per submolt: {config['posts_per_submolt']}")
    print(f"Sort: {config['sort']}")
    print()
    
    results = scrape_all(config)
    
    print()
    print(f"=== COMPLETE ===")
    print(f"Total posts: {results['stats']['total_posts']}")
    print(f"Successful: {results['stats']['successful']}")
    print(f"Failed: {results['stats']['failed']}")
    
    # Save manifest
    manifest_file = Path(config['output_dir']) / "scrape_manifest.json"
    with open(manifest_file, 'w') as f:
        json.dump(results, f, indent=2)
    print(f"Manifest: {manifest_file}")


if __name__ == "__main__":
    main()
