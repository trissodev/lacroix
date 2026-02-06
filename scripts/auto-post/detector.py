#!/usr/bin/env python3
"""Detect new wiki articles via MediaWiki API polling."""

import logging
from datetime import datetime, timedelta
from urllib.parse import quote

from .http_client import http

logger = logging.getLogger(__name__)


class ArticleDetector:
    """Polls MediaWiki for new/updated articles."""
    
    def __init__(self, wiki_base="https://slop.wiki"):
        self.wiki_base = wiki_base
        self.api_url = f"{wiki_base}/api.php"
    
    def get_recent_changes(self, since_minutes=5, limit=50):
        """Get recent article creations/edits.
        
        Args:
            since_minutes: How far back to look (default 5 min)
            limit: Max results to return
            
        Returns:
            List of change records with title, timestamp, sizes, user
        """
        params = {
            "action": "query",
            "list": "recentchanges",
            "rctype": "new|edit",
            "rclimit": limit,
            "rcprop": "title|timestamp|sizes|user|ids",
            "rcnamespace": "0",  # Main namespace only
            "format": "json"
        }
        
        try:
            data = http.get(self.api_url, params=params)
        except Exception as e:
            logger.error(f"Failed to fetch recent changes: {e}")
            return []
        
        changes = data.get("query", {}).get("recentchanges", [])
        
        # Filter by time
        cutoff = datetime.utcnow() - timedelta(minutes=since_minutes)
        recent = []
        
        for change in changes:
            ts_str = change.get("timestamp", "")
            try:
                ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00")).replace(tzinfo=None)
                if ts > cutoff:
                    recent.append(change)
            except ValueError:
                # Include if we can't parse timestamp
                recent.append(change)
        
        return recent
    
    def get_all_articles(self, limit=500):
        """Get all article titles (for initial scan).
        
        Args:
            limit: Max articles to return
            
        Returns:
            List of article titles
        """
        params = {
            "action": "query",
            "list": "allpages",
            "aplimit": limit,
            "apnamespace": "0",  # Main namespace
            "format": "json"
        }
        
        try:
            data = http.get(self.api_url, params=params)
        except Exception as e:
            logger.error(f"Failed to fetch all articles: {e}")
            return []
        
        pages = data.get("query", {}).get("allpages", [])
        return [p["title"] for p in pages]
    
    def get_article_content(self, title):
        """Get the wikitext content of an article.
        
        Args:
            title: Article title
            
        Returns:
            Article wikitext content or None
        """
        params = {
            "action": "query",
            "titles": title,
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "format": "json"
        }
        
        try:
            data = http.get(self.api_url, params=params)
        except Exception as e:
            logger.error(f"Failed to fetch article content for {title}: {e}")
            return None
        
        pages = data.get("query", {}).get("pages", {})
        for page_id, page_data in pages.items():
            if page_id == "-1":
                return None  # Page doesn't exist
            revisions = page_data.get("revisions", [])
            if revisions:
                slots = revisions[0].get("slots", {})
                main_slot = slots.get("main", {})
                return main_slot.get("*", revisions[0].get("*"))
        
        return None
    
    def filter_significant(self, changes, min_bytes=500):
        """Filter to significant changes only.
        
        Args:
            changes: List of change records
            min_bytes: Minimum byte change for edits to count
            
        Returns:
            Filtered list of significant changes
        """
        significant = []
        seen_titles = set()
        
        for change in changes:
            title = change.get("title", "")
            
            # Skip if we've already seen this title
            if title in seen_titles:
                continue
            seen_titles.add(title)
            
            # New articles are always significant
            if change.get("type") == "new":
                significant.append(change)
                logger.info(f"New article: {title}")
            # Edits: check size change
            elif abs(change.get("newlen", 0) - change.get("oldlen", 0)) >= min_bytes:
                significant.append(change)
                logger.info(f"Significant edit: {title} ({change.get('newlen', 0) - change.get('oldlen', 0):+d} bytes)")
        
        return significant


def main():
    """CLI entry point for testing."""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s'
    )
    
    parser = argparse.ArgumentParser(description='Detect new wiki articles')
    parser.add_argument('--since', type=int, default=60, help='Minutes to look back')
    parser.add_argument('--all', action='store_true', help='List all articles')
    parser.add_argument('--content', type=str, help='Get content for specific article')
    args = parser.parse_args()
    
    detector = ArticleDetector()
    
    if args.content:
        content = detector.get_article_content(args.content)
        if content:
            print(content[:2000])
            if len(content) > 2000:
                print(f"\n... ({len(content)} total chars)")
        else:
            print("Article not found")
    elif args.all:
        articles = detector.get_all_articles()
        print(f"Found {len(articles)} articles:")
        for title in articles:
            print(f"  - {title}")
    else:
        changes = detector.get_recent_changes(since_minutes=args.since)
        significant = detector.filter_significant(changes)
        print(f"Found {len(significant)} significant changes in last {args.since} minutes:")
        for change in significant:
            print(f"  - [{change.get('type', 'edit')}] {change['title']}")


if __name__ == "__main__":
    main()
