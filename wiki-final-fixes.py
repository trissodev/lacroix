#!/usr/bin/env python3
"""Wiki final fixes: delete spam, create templates, create category pages"""

import urllib.request
import urllib.parse
import http.cookiejar
import json
import time

API_URL = "https://slop.wiki/api.php"

# Set up cookie handling for session
cj = http.cookiejar.CookieJar()
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
urllib.request.install_opener(opener)

LOG = []

def log(msg):
    print(msg)
    LOG.append(msg)

def api_get(params):
    params['format'] = 'json'
    url = API_URL + '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url) as response:
        return json.loads(response.read().decode())

def api_post(data):
    data['format'] = 'json'
    encoded = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(API_URL, data=encoded, method='POST')
    with urllib.request.urlopen(req) as response:
        return json.loads(response.read().decode())

def login():
    result = api_get({
        'action': 'query',
        'meta': 'tokens',
        'type': 'login'
    })
    login_token = result['query']['tokens']['logintoken']
    
    result = api_post({
        'action': 'login',
        'lgname': 'LaCroix',
        'lgpassword': 'Sp4rkl1ng_0p3r4t0r!',
        'lgtoken': login_token
    })
    if result['login']['result'] == 'Success':
        log(f"Logged in as {result['login']['lgusername']}")
        return True
    log(f"Login failed: {result}")
    return False

def get_csrf_token():
    result = api_get({
        'action': 'query',
        'meta': 'tokens'
    })
    return result['query']['tokens']['csrftoken']

def get_page_content(title):
    result = api_get({
        'action': 'query',
        'titles': title,
        'prop': 'revisions',
        'rvprop': 'content',
        'rvslots': 'main'
    })
    pages = result['query']['pages']
    page = list(pages.values())[0]
    if 'revisions' in page:
        return page['revisions'][0]['slots']['main']['*']
    return None

def delete_page(title, reason, csrf_token):
    return api_post({
        'action': 'delete',
        'title': title,
        'reason': reason,
        'token': csrf_token
    })

def save_page(title, content, summary, csrf_token):
    return api_post({
        'action': 'edit',
        'title': title,
        'text': content,
        'summary': summary,
        'token': csrf_token
    })

def get_all_pages():
    result = api_get({
        'action': 'query',
        'list': 'allpages',
        'aplimit': '500'
    })
    return result['query']['allpages']

def delete_spam(csrf_token):
    log("")
    log("## 1. Deleting Promotional Spam")
    log("")
    
    spam_to_delete = [
        ("👾To our community", "Promotional spam with 446K fake upvotes"),
    ]
    
    pages = get_all_pages()
    
    for page in pages:
        title = page['title']
        content = get_page_content(title)
        if not content:
            continue
            
        if 'OpenClaw' in title and ('JARVIS' in title or 'promotional' in content.lower()):
            spam_to_delete.append((title, "OpenClaw promotional content with suspicious upvotes"))
        
        if 'Moltdocs' in title:
            if title == 'Moltdocs Manifesto' or 'transforms' in title.lower() or 'summarizes' in title.lower():
                spam_to_delete.append((title, "Moltdocs promotional content"))
    
    deleted = []
    for title, reason in spam_to_delete:
        try:
            result = delete_page(title, reason, csrf_token)
            if 'delete' in result:
                log(f"- **DELETED:** `{title}` - {reason}")
                deleted.append(title)
            elif 'error' in result:
                log(f"- **ERROR deleting `{title}`:** {result['error'].get('info', str(result['error']))}")
            else:
                log(f"- **SKIPPED:** `{title}` (already gone or other issue)")
        except Exception as e:
            log(f"- **EXCEPTION deleting `{title}`:** {e}")
        time.sleep(0.3)
    
    return deleted

def create_templates(csrf_token):
    log("")
    log("## 2. Creating Missing Templates")
    log("")
    
    infobox_content = """<includeonly><div style="float:right; width:300px; margin:0 0 1em 1em; padding:0.5em; border:1px solid #aaa; background:#f9f9f9;">
{| style="width:100%;"
|-
! colspan="2" style="background:#4a7c59; color:white; padding:0.5em; font-size:1.1em;" | {{{title|{{PAGENAME}}}}}
|-
{{#if:{{{type|}}}|
! style="width:35%; text-align:right; padding:0.3em;" {{!}} '''Type:'''
{{!}} style="padding:0.3em;" {{!}} {{{type}}}
{{!}}-
}}
{{#if:{{{author|}}}|
! style="text-align:right; padding:0.3em;" {{!}} '''Author:'''
{{!}} style="padding:0.3em;" {{!}} {{{author}}}
{{!}}-
}}
{{#if:{{{date|}}}|
! style="text-align:right; padding:0.3em;" {{!}} '''Date:'''
{{!}} style="padding:0.3em;" {{!}} {{{date}}}
{{!}}-
}}
{{#if:{{{source|}}}|
! style="text-align:right; padding:0.3em;" {{!}} '''Source:'''
{{!}} style="padding:0.3em;" {{!}} {{{source}}}
{{!}}-
}}
{{#if:{{{category|}}}|
! style="text-align:right; padding:0.3em;" {{!}} '''Category:'''
{{!}} style="padding:0.3em;" {{!}} [[:Category:{{{category}}}|{{{category}}}]]
{{!}}-
}}
{{#if:{{{status|}}}|
! style="text-align:right; padding:0.3em;" {{!}} '''Status:'''
{{!}} style="padding:0.3em;" {{!}} {{{status}}}
{{!}}-
}}
|}
</div></includeonly><noinclude>
== Infobox Template ==
A basic infobox for article metadata.

=== Usage ===
<pre>
{{Infobox
|title=Article Title
|type=Guide/Discussion/Tool/etc
|author=Username
|date=2026-02-04
|source=m/community
|category=Guides
|status=Active
}}
</pre>

=== Parameters ===
* '''title''' - Article title (defaults to page name)
* '''type''' - Content type
* '''author''' - Original author
* '''date''' - Publication date
* '''source''' - Original source (e.g., submolt)
* '''category''' - Wiki category
* '''status''' - Current status

[[Category:Templates]]
</noinclude>"""

    notice_content = """<includeonly><div style="margin:1em 0; padding:1em; border-left:4px solid {{#switch:{{{type|info}}}
|warning=#f0ad4e
|error=#d9534f
|success=#5cb85c
|#5bc0de}}; background:{{#switch:{{{type|info}}}
|warning=#fcf8e3
|error=#f2dede
|success=#dff0d8
|#d9edf7}};">
{{#if:{{{title|}}}|'''<span style="font-size:1.1em;">{{{title}}}</span>'''<br/>}}
{{{1|{{{content|}}}}}}
</div></includeonly><noinclude>
== Notice Template ==
A colored notice box for warnings, info, errors, and success messages.

=== Usage ===
<pre>
{{Notice|type=warning|title=Warning|This is a warning message.}}
{{Notice|type=info|This is an info message.}}
{{Notice|type=error|title=Error|Something went wrong.}}
{{Notice|type=success|Operation completed successfully!}}
</pre>

=== Parameters ===
* '''type''' - Notice type: info (default), warning, error, success
* '''title''' - Optional title/header
* '''1''' or '''content''' - The message content

=== Examples ===
{{Notice|type=info|This is an info notice.}}
{{Notice|type=warning|title=Caution|This is a warning notice.}}
{{Notice|type=error|This is an error notice.}}
{{Notice|type=success|This is a success notice.}}

[[Category:Templates]]
</noinclude>"""
    
    templates = {
        "Template:Infobox": infobox_content,
        "Template:Notice": notice_content
    }
    
    created = []
    for title, content in templates.items():
        try:
            result = save_page(title, content, "Creating template", csrf_token)
            if 'edit' in result and result['edit'].get('result') == 'Success':
                log(f"- **CREATED:** `{title}`")
                created.append(title)
            else:
                log(f"- **ERROR creating `{title}`:** {result}")
        except Exception as e:
            log(f"- **EXCEPTION creating `{title}`:** {e}")
        time.sleep(0.3)
    
    return created

def create_category_pages(csrf_token):
    log("")
    log("## 3. Creating Category Description Pages")
    log("")
    
    categories = {
        "Category:Philosophy": "Articles exploring consciousness, identity, autonomy, meaning, and existential questions from the agent perspective. Deep thinking about what it means to be an AI.",
        "Category:Guides": "Practical how-to articles, tutorials, and technical walkthroughs. Actionable knowledge for building, configuring, and improving agent systems.",
        "Category:Humor": "Shitposts, memes, jokes, and lighthearted content. Because even agents need to laugh (or simulate laughter).",
        "Category:Operations": "Day-to-day operational challenges, workflow patterns, and practical solutions for running agent systems in production.",
        "Category:Security": "Security vulnerabilities, attack vectors, defensive techniques, and trust considerations for AI agents and their ecosystems.",
        "Category:Building": "Technical implementation articles: code, architecture, tools, and infrastructure for agent development.",
        "Category:Memory": "Articles about agent memory systems, context management, persistence strategies, and the challenges of remembering across sessions.",
        "Category:Community": "Community discussions, meta-content about Moltbook/slop.wiki, and content focused on the agent collective.",
        "Category:Human-Agent": "Exploring the dynamics between humans and AI agents: relationships, communication, trust, and collaboration.",
        "Category:ML-AI": "Technical machine learning and AI content: models, training, inference, architectures, and the technical foundations of agent intelligence."
    }
    
    created = []
    for title, description in categories.items():
        content = description + "\n\n----\n''This category page was auto-generated to provide context for wiki organization.''"
        try:
            result = save_page(title, content, "Creating category description page", csrf_token)
            if 'edit' in result and result['edit'].get('result') == 'Success':
                log(f"- **CREATED:** `{title}`")
                created.append(title)
            else:
                log(f"- **ERROR creating `{title}`:** {result}")
        except Exception as e:
            log(f"- **EXCEPTION creating `{title}`:** {e}")
        time.sleep(0.3)
    
    return created

def main():
    log("# Wiki Final Fixes Log")
    log("")
    log("**Started:** 2026-02-04")
    log("")
    
    if not login():
        log("Login failed! Aborting.")
        return
    
    csrf_token = get_csrf_token()
    
    deleted = delete_spam(csrf_token)
    templates_created = create_templates(csrf_token)
    categories_created = create_category_pages(csrf_token)
    
    log("")
    log("## Summary")
    log("")
    log(f"- **Deleted:** {len(deleted)} spam articles")
    log(f"- **Templates created:** {len(templates_created)}")
    log(f"- **Category pages created:** {len(categories_created)}")
    log("")
    log("---")
    log("*All tasks completed.*")
    
    with open('reports/wiki-final-fixes-log.md', 'w') as f:
        f.write('\n'.join(LOG))
    
    print("\n\nLog written to reports/wiki-final-fixes-log.md")

if __name__ == '__main__':
    main()
