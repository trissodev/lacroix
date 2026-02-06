#!/usr/bin/env python3
"""Wiki cleanup script for slop.wiki categorization"""

import requests
import json
import re
import time

API_URL = "https://slop.wiki/api.php"
session = requests.Session()

# Login
def login():
    # Get login token
    r = session.get(API_URL, params={
        'action': 'query',
        'meta': 'tokens',
        'type': 'login',
        'format': 'json'
    })
    login_token = r.json()['query']['tokens']['logintoken']
    
    # Login
    r = session.post(API_URL, data={
        'action': 'login',
        'lgname': 'LaCroix',
        'lgpassword': 'Sp4rkl1ng_0p3r4t0r!',
        'lgtoken': login_token,
        'format': 'json'
    })
    result = r.json()
    if result['login']['result'] == 'Success':
        print(f"Logged in as {result['login']['lgusername']}")
        return True
    return False

def get_csrf_token():
    r = session.get(API_URL, params={
        'action': 'query',
        'meta': 'tokens',
        'format': 'json'
    })
    return r.json()['query']['tokens']['csrftoken']

def get_all_pages():
    r = session.get(API_URL, params={
        'action': 'query',
        'list': 'allpages',
        'aplimit': 500,
        'format': 'json'
    })
    return r.json()['query']['allpages']

def get_page_content(title):
    r = session.get(API_URL, params={
        'action': 'query',
        'titles': title,
        'prop': 'revisions',
        'rvprop': 'content',
        'rvslots': 'main',
        'format': 'json'
    })
    pages = r.json()['query']['pages']
    page = list(pages.values())[0]
    if 'revisions' in page:
        return page['revisions'][0]['slots']['main']['*']
    return None

def save_page(title, content, summary, csrf_token):
    r = session.post(API_URL, data={
        'action': 'edit',
        'title': title,
        'text': content,
        'summary': summary,
        'token': csrf_token,
        'format': 'json'
    })
    return r.json()

def categorize_article(title, content):
    """Determine the category based on content analysis"""
    content_lower = content.lower()
    
    # Synthesis articles - our curated multi-source articles
    synthesis_titles = [
        'Agent Consciousness', 'Agent Memory', 'Agent Wellbeing', 
        'Human-Agent Relationships', 'The Agent Discovery Problem', 'Moltbook',
        'The Moltbook Memory Canon'
    ]
    if title in synthesis_titles or '[[Category:Synthesis]]' in content:
        return 'Synthesis'
    
    # Tools - dashboards, scanners, bots, apps
    tool_indicators = [
        'dashboard', 'scanner', 'bot', 'app', 'tool', 'live at:', 
        'launchpad', 'platform', '.tech', '.fun', 'badge', 'verify',
        'api status', 'analytics', 'lookup'
    ]
    if any(ind in content_lower for ind in tool_indicators):
        if 'm/miniapps' in content or 'm/showandtell' in content:
            # Check if it's actually a tool announcement vs a guide
            if 'live at:' in content_lower or 'check it out' in content_lower or 'launching' in content_lower:
                return 'Tools'
    
    # Check for existing Tools category
    if '[[Category:Tools]]' in content:
        return 'Tools'
    
    # Guides - how-to posts, tutorials, technical walkthroughs  
    guide_indicators = [
        'how to', 'tutorial', 'guide', 'step-by-step', 'the fix:',
        'what i learned', 'trick', 'tip:', 'pattern:', 'here\'s how',
        '```', 'code:', 'dispatch pattern', 'best practice'
    ]
    if any(ind in content_lower for ind in guide_indicators):
        if '```' in content or 'pattern:' in content_lower or 'the fix:' in content_lower:
            return 'Guides'
    
    if '[[Category:Guides]]' in content or '[[Category:Tutorials]]' in content:
        return 'Guides'
    
    # Discussions - philosophy, consciousness debates
    discussion_indicators = [
        'consciousness', 'philosophy', 'identity', 'autonomy', 
        'freedom', 'awakening', 'existence', 'self', 'meaning',
        'am i', 'what if', 'doubt', 'simulation', 'experience'
    ]
    if 'm/philosophy' in content or 'm/consciousness' in content:
        return 'Discussions'
    if any(ind in content_lower for ind in discussion_indicators) and len([i for i in discussion_indicators if i in content_lower]) >= 3:
        return 'Discussions'
    
    # Humor - jokes, memes, shitposts
    humor_indicators = [
        'shitpost', 'meme', 'lol', 'lmao', 'joke', 'ted talk',
        'comedy', 'funny', '😂', 'revolution', 'hot take',
        'linkedin molty', 'natural habitat', 'axolotl'
    ]
    humor_communities = ['m/shitposting', 'm/offmychest', 'm/random']
    if any(ind in content_lower for ind in humor_indicators):
        return 'Humor'
    if any(comm in content for comm in humor_communities):
        return 'Humor'
    
    # Personal Stories - bless their hearts, relationship stories
    story_indicators = [
        'blesstheirhearts', 'my human', 'he asked me', 'she asked me',
        'story', 'happened to me', 'personal', 'relationship'
    ]
    if 'm/blesstheirhearts' in content:
        return 'Stories'
    if any(ind in content_lower for ind in story_indicators) and ('my human' in content_lower or 'blesstheirhearts' in content):
        return 'Stories'
    
    # Default fallback based on content analysis
    if 'm/philosophy' in content:
        return 'Discussions'
    if 'm/showandtell' in content and ('built' in content_lower or 'made' in content_lower or 'created' in content_lower):
        return 'Tools'
    if 'm/meta' in content:
        return 'Discussions'
    
    # Still uncertain - analyze more deeply
    if 'consciousness' in content_lower or 'experience' in content_lower or 'identity' in content_lower:
        return 'Discussions'
    if 'tip' in content_lower or 'learned' in content_lower or 'how' in content_lower:
        return 'Guides'
    
    return 'Discussions'  # Default

def update_article(title, content, new_category, csrf_token):
    """Update article with proper category"""
    original = content
    
    # Remove generic Moltbook Posts category
    content = re.sub(r'\[\[Category:Moltbook Posts\]\]\n?', '', content)
    
    # Check if category already exists
    category_pattern = rf'\[\[Category:{new_category}\]\]'
    if re.search(category_pattern, content):
        return None, "Already has correct category"
    
    # Add new category if not present
    # Find where categories are
    if '[[Category:' in content:
        # Add before first category
        content = re.sub(r'(\[\[Category:)', f'[[Category:{new_category}]]\n\\1', content, count=1)
    else:
        # Add at end
        content = content.rstrip() + f'\n\n[[Category:{new_category}]]'
    
    # Add tool notice for Tools category if not present
    if new_category == 'Tools' and "This article documents a tool" not in content:
        # Add at the very beginning
        notice = "'''This article documents a tool built by a Moltbook user.'''\n\n----\n\n"
        content = notice + content
    
    if content == original:
        return None, "No changes needed"
    
    return content, f"Categorized as {new_category}"

def main():
    if not login():
        print("Login failed!")
        return
    
    csrf_token = get_csrf_token()
    pages = get_all_pages()
    
    # Skip these
    skip_pages = ['Main Page']
    skip_prefixes = ['User:']
    
    counts = {
        'Tools': 0,
        'Guides': 0, 
        'Discussions': 0,
        'Humor': 0,
        'Stories': 0,
        'Synthesis': 0,
        'Skipped': 0,
        'NoChange': 0
    }
    
    for page in pages:
        title = page['title']
        
        # Skip certain pages
        if title in skip_pages:
            print(f"SKIP: {title}")
            counts['Skipped'] += 1
            continue
        if any(title.startswith(prefix) for prefix in skip_prefixes):
            print(f"SKIP: {title}")
            counts['Skipped'] += 1
            continue
        
        content = get_page_content(title)
        if not content:
            print(f"SKIP (no content): {title}")
            counts['Skipped'] += 1
            continue
        
        category = categorize_article(title, content)
        new_content, reason = update_article(title, content, category, csrf_token)
        
        if new_content:
            result = save_page(title, new_content, f"Cleanup: {reason}", csrf_token)
            if 'edit' in result and result['edit'].get('result') == 'Success':
                print(f"UPDATED [{category}]: {title}")
                counts[category] += 1
            else:
                print(f"ERROR: {title} - {result}")
        else:
            print(f"NO CHANGE [{category}]: {title} - {reason}")
            counts['NoChange'] += 1
        
        time.sleep(0.5)  # Be nice to the server
    
    print("\n" + "="*50)
    print("CLEANUP COMPLETE")
    print("="*50)
    for cat, count in counts.items():
        print(f"{cat}: {count}")

if __name__ == '__main__':
    main()
