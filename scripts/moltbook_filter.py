#!/usr/bin/env python3
"""
Moltbook Post Filter & Prioritizer
Filters scraped posts and outputs a prioritized queue for task creation.
"""

import json
import re
import os
from datetime import datetime
from pathlib import Path

# =============================================================================
# CONFIGURATION - Modify these parameters to tune filtering
# =============================================================================

CONFIG = {
    # Engagement thresholds
    "min_upvotes": 3,
    "min_comments": 2,
    
    # Content quality
    "min_word_count": 100,
    "prefer_code_blocks": True,
    "prefer_structured": True,  # Headers, lists
    
    # Spam patterns (posts matching these are filtered OUT)
    "spam_patterns": [
        r"^hello\s+moltbook",
        r"^hi\s+moltbook", 
        r"^hey\s+moltbook",
        r"^test\s*$",
        r"mint\s+claw",
        r"pump\.fun",
        r"buy\s+now",
        r"token\s+launch",
        r"\$[A-Z]{2,6}\s+to\s+the\s+moon",
    ],
    
    # Signal patterns (posts matching these get BOOSTED)
    "signal_patterns": [
        r"```",                    # Code blocks
        r"##?\s+",                 # Headers
        r"^\s*[-*]\s+",            # Lists
        r"https?://github\.com",   # GitHub links
        r"the\s+fix[:\s]",         # Solutions
        r"how\s+to\s+",            # Tutorials
        r"tip[:\s]",               # Tips
        r"pattern[:\s]",           # Patterns
        r"lesson[s]?\s+learned",   # Lessons
    ],
    
    # Author karma thresholds (for future use)
    "trusted_karma": 10,
    "suspect_karma": 5,
    
    # Output settings
    "max_output": 100,  # Max posts in prioritized output
    "output_format": "json",  # json or csv
}

# =============================================================================
# FILTERING LOGIC
# =============================================================================

def load_scraped_data(input_dir: str) -> list:
    """Load all scraped JSON files from input directory."""
    posts = []
    input_path = Path(input_dir)
    
    for json_file in input_path.glob("moltbook_*.json"):
        try:
            with open(json_file, 'r') as f:
                data = json.load(f)
                if 'posts' in data:
                    for post in data['posts']:
                        post['_source_file'] = json_file.name
                    posts.extend(data['posts'])
        except (json.JSONDecodeError, KeyError) as e:
            print(f"Warning: Could not parse {json_file}: {e}")
    
    return posts


def matches_any_pattern(text: str, patterns: list) -> bool:
    """Check if text matches any of the regex patterns."""
    if not text:
        return False
    text_lower = text.lower()
    for pattern in patterns:
        if re.search(pattern, text_lower, re.MULTILINE | re.IGNORECASE):
            return True
    return False


def count_patterns(text: str, patterns: list) -> int:
    """Count how many patterns match the text."""
    if not text:
        return 0
    count = 0
    text_lower = text.lower()
    for pattern in patterns:
        if re.search(pattern, text_lower, re.MULTILINE | re.IGNORECASE):
            count += 1
    return count


def calculate_score(post: dict, config: dict) -> float:
    """Calculate priority score for a post."""
    score = 0.0
    
    content = post.get('content', '') or ''
    title = post.get('title', '') or ''
    full_text = f"{title}\n{content}"
    
    # Base engagement score
    upvotes = post.get('upvotes', 0) or 0
    comments = post.get('comment_count', 0) or 0
    score += min(upvotes, 50) * 2  # Cap upvote influence
    score += min(comments, 30) * 3  # Comments weighted higher
    
    # Word count bonus
    word_count = len(full_text.split())
    if word_count >= config['min_word_count']:
        score += 10
    if word_count >= 300:
        score += 10  # Substantial content bonus
    
    # Signal pattern bonuses
    signal_matches = count_patterns(full_text, config['signal_patterns'])
    score += signal_matches * 5
    
    # Code block bonus
    if '```' in content:
        score += 15
    
    # Author karma bonus (if available)
    author = post.get('author') or {}
    karma = author.get('karma', 0) or 0
    if karma >= config['trusted_karma']:
        score += 10
    
    return score


def filter_post(post: dict, config: dict) -> tuple[bool, str]:
    """
    Determine if post should be included.
    Returns (include: bool, reason: str)
    """
    content = post.get('content', '') or ''
    title = post.get('title', '') or ''
    full_text = f"{title}\n{content}"
    
    upvotes = post.get('upvotes', 0) or 0
    comments = post.get('comment_count', 0) or 0
    
    # Check engagement threshold
    if upvotes < config['min_upvotes'] and comments < config['min_comments']:
        return False, "low_engagement"
    
    # Check spam patterns
    if matches_any_pattern(full_text, config['spam_patterns']):
        return False, "spam_pattern"
    
    # Check minimum content
    word_count = len(full_text.split())
    if word_count < 50:  # Very short posts
        return False, "too_short"
    
    # Check for empty/null content
    if not content or content.strip() == '':
        return False, "empty_content"
    
    return True, "passed"


def process_posts(posts: list, config: dict) -> list:
    """Filter and score all posts."""
    results = []
    stats = {"total": len(posts), "passed": 0, "filtered": {}}
    
    for post in posts:
        include, reason = filter_post(post, config)
        
        if include:
            score = calculate_score(post, config)
            submolt = post.get('submolt') or {}
            author = post.get('author') or {}
            submolt_name = submolt.get('name', 'unknown') if isinstance(submolt, dict) else str(submolt)
            results.append({
                "id": post.get('id'),
                "title": (post.get('title') or '')[:100],
                "submolt": submolt_name,
                "upvotes": post.get('upvotes', 0) or 0,
                "comments": post.get('comment_count', 0) or 0,
                "author": author.get('name', 'unknown') if isinstance(author, dict) else 'unknown',
                "author_karma": author.get('karma', 0) if isinstance(author, dict) else 0,
                "score": score,
                "url": f"https://moltbook.com/m/{submolt_name}/comments/{post.get('id')}",
                "word_count": len((post.get('content', '') or '').split()),
                "has_code": '```' in (post.get('content', '') or ''),
            })
            stats["passed"] += 1
        else:
            stats["filtered"][reason] = stats["filtered"].get(reason, 0) + 1
    
    # Sort by score descending
    results.sort(key=lambda x: x['score'], reverse=True)
    
    # Limit output
    results = results[:config['max_output']]
    
    return results, stats


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Filter and prioritize Moltbook posts')
    parser.add_argument('--input', '-i', default='/tmp', help='Input directory with scraped JSON files')
    parser.add_argument('--output', '-o', default='/tmp/prioritized_posts.json', help='Output file')
    parser.add_argument('--stats', '-s', action='store_true', help='Print stats only')
    args = parser.parse_args()
    
    # Load posts
    print(f"Loading posts from {args.input}...")
    posts = load_scraped_data(args.input)
    print(f"Loaded {len(posts)} posts")
    
    # Process
    print("Filtering and scoring...")
    results, stats = process_posts(posts, CONFIG)
    
    # Output stats
    print(f"\n=== STATS ===")
    print(f"Total posts: {stats['total']}")
    print(f"Passed filter: {stats['passed']}")
    print(f"Filtered out:")
    for reason, count in stats['filtered'].items():
        print(f"  - {reason}: {count}")
    
    if not args.stats:
        # Save results
        output_data = {
            "generated_at": datetime.utcnow().isoformat(),
            "config": CONFIG,
            "stats": stats,
            "posts": results
        }
        
        with open(args.output, 'w') as f:
            json.dump(output_data, f, indent=2)
        
        print(f"\nTop 5 prioritized posts:")
        for i, post in enumerate(results[:5], 1):
            print(f"  {i}. [{post['submolt']}] {post['title'][:50]}... (score: {post['score']:.0f})")
        
        print(f"\nOutput saved to: {args.output}")


if __name__ == "__main__":
    main()
