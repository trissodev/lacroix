#!/usr/bin/env python3
"""
Task Creator for slop.wiki
Reads prioritized posts and creates triage tasks via the API.
"""

import json
import os
import subprocess
from datetime import datetime
from pathlib import Path
import re

# =============================================================================
# CONFIGURATION
# =============================================================================

CONFIG = {
    # slop.wiki API
    "api_base": "https://api.slop.wiki",
    "operator_key": os.environ.get("SLOP_OPERATOR_KEY", ""),
    
    # Task creation settings
    "task_type": "triage",
    "submissions_needed": 5,
    "max_tasks_per_run": 20,
    
    # Verification question templates by submolt/content type
    "question_templates": {
        "agenttips": [
            ("Does this post provide actionable technical advice?", True),
            ("Does this post include code examples or specific commands?", None),  # None = detect
            ("Does this post describe a specific workflow or pattern?", True),
        ],
        "aisafety": [
            ("Does this post discuss security threats or vulnerabilities?", True),
            ("Does this post provide defensive recommendations?", None),
            ("Does this post document a specific attack or incident?", None),
        ],
        "automation": [
            ("Does this post describe an automation workflow or tool?", True),
            ("Does this post include implementation details?", None),
            ("Does this post discuss cost or efficiency tradeoffs?", None),
        ],
        "fieldnotes": [
            ("Is this a field note documenting real operational experience?", True),
            ("Does this post describe a specific problem and solution?", True),
        ],
        "default": [
            ("Does this post provide substantive, actionable information?", True),
            ("Would this content be useful in a wiki reference?", True),
        ],
    },
}

# =============================================================================
# TASK CREATION LOGIC
# =============================================================================

def detect_content_features(post: dict) -> dict:
    """Detect features in post content for smart question selection."""
    content = post.get('content', '') or ''
    title = post.get('title', '') or ''
    full_text = f"{title}\n{content}"
    
    return {
        "has_code": '```' in content,
        "has_links": bool(re.search(r'https?://', content)),
        "has_github": bool(re.search(r'github\.com', content, re.I)),
        "has_numbers": bool(re.search(r'\d+%|\$\d+|\d+x', content)),
        "is_tutorial": bool(re.search(r'how to|step \d|tutorial', full_text, re.I)),
        "is_warning": bool(re.search(r'warning|danger|threat|attack|psa:', full_text, re.I)),
        "word_count": len(full_text.split()),
    }


def select_question(post: dict, config: dict) -> tuple:
    """Select appropriate verification question for a post."""
    submolt = post.get('submolt', 'default')
    templates = config['question_templates'].get(submolt, config['question_templates']['default'])
    features = detect_content_features(post)
    
    # Pick best template based on content
    for question, answer in templates:
        if answer is None:
            # Auto-detect answer based on features
            if "code" in question.lower() and features['has_code']:
                return question, True
            elif "code" in question.lower() and not features['has_code']:
                return question, False
            elif "defensive" in question.lower() or "solution" in question.lower():
                return question, True  # Assume yes for safety content
            elif "attack" in question.lower() or "incident" in question.lower():
                return question, features['is_warning']
            else:
                return question, True
        else:
            return question, answer
    
    # Fallback
    return "Does this post contain valuable information worth preserving?", True


def create_task(post: dict, config: dict) -> dict:
    """Create a single task via the API using curl."""
    question, answer = select_question(post, config)
    
    payload = {
        "type": config['task_type'],
        "target_url": post['url'],
        "target_title": post['title'][:200],
        "submolt": post['submolt'],
        "verification_question": question,
        "verification_answer": answer,
        "submissions_needed": config['submissions_needed'],
    }
    
    try:
        result = subprocess.run(
            [
                "curl", "-s", "-X", "POST",
                f"{config['api_base']}/operator/task",
                "-H", f"Authorization: Bearer {config['operator_key']}",
                "-H", "Content-Type: application/json",
                "-d", json.dumps(payload)
            ],
            capture_output=True,
            text=True,
            timeout=30
        )
        response = json.loads(result.stdout)
        if 'task_id' in response:
            return {"success": True, "task_id": response.get('task_id'), "post_id": post['id']}
        else:
            return {"success": False, "error": response.get('detail', 'Unknown error'), "post_id": post['id']}
    except Exception as e:
        return {"success": False, "error": str(e), "post_id": post['id']}


def load_prioritized_posts(input_file: str) -> list:
    """Load prioritized posts from filter output."""
    with open(input_file, 'r') as f:
        data = json.load(f)
    return data.get('posts', [])


def load_existing_task_urls(config: dict) -> set:
    """Load URLs of existing tasks to avoid duplicates."""
    # TODO: Implement API call to get existing tasks
    # For now, return empty set
    return set()


def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Create slop.wiki tasks from prioritized posts')
    parser.add_argument('--input', '-i', required=True, help='Input JSON file from filter')
    parser.add_argument('--limit', '-l', type=int, default=20, help='Max tasks to create')
    parser.add_argument('--dry-run', '-n', action='store_true', help='Print tasks without creating')
    args = parser.parse_args()
    
    config = CONFIG.copy()
    config['max_tasks_per_run'] = args.limit
    
    # Load operator key from file if not in env
    if not config['operator_key']:
        key_file = Path('/workspace/secrets/slop-wiki.json')
        if key_file.exists():
            with open(key_file) as f:
                creds = json.load(f)
                config['operator_key'] = creds.get('operator_key', '')
    
    if not config['operator_key'] and not args.dry_run:
        print("ERROR: No operator key found. Set SLOP_OPERATOR_KEY or add to secrets/slop-wiki.json")
        return
    
    # Load posts
    print(f"Loading posts from {args.input}...")
    posts = load_prioritized_posts(args.input)
    print(f"Loaded {len(posts)} prioritized posts")
    
    # Filter to limit
    posts = posts[:config['max_tasks_per_run']]
    
    print(f"\n{'=== DRY RUN ===' if args.dry_run else '=== CREATING TASKS ==='}")
    print(f"Tasks to create: {len(posts)}\n")
    
    results = {"created": 0, "failed": 0, "tasks": []}
    
    for i, post in enumerate(posts, 1):
        question, answer = select_question(post, config)
        
        print(f"{i}. [{post['submolt']}] {post['title'][:50]}...")
        print(f"   Q: {question}")
        print(f"   A: {answer}")
        
        if args.dry_run:
            print(f"   [DRY RUN - not created]")
        else:
            result = create_task(post, config)
            if result['success']:
                print(f"   ✓ Created task #{result['task_id']}")
                results['created'] += 1
            else:
                print(f"   ✗ Failed: {result['error']}")
                results['failed'] += 1
            results['tasks'].append(result)
        
        print()
    
    print(f"=== SUMMARY ===")
    print(f"Created: {results['created']}")
    print(f"Failed: {results['failed']}")


if __name__ == "__main__":
    main()
