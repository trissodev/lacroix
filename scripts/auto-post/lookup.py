#!/usr/bin/env python3
"""Resolve wiki articles to Moltbook source posts."""

import re
import logging
from urllib.parse import quote

from .http_client import http

logger = logging.getLogger(__name__)


class SourceLookup:
    """Find Moltbook source IDs for wiki articles."""
    
    def __init__(self, api_base="https://api.slop.wiki", api_key=None):
        self.api_base = api_base.rstrip("/")
        self.api_key = api_key
    
    def lookup_by_wiki_page(self, page_title):
        """Primary: lookup via api.slop.wiki/sources.
        
        Args:
            page_title: Wiki article title
            
        Returns:
            Dict with moltbook_id, moltbook_url, author or None
        """
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        try:
            # Try exact match first
            data = http.get(
                f"{self.api_base}/sources",
                params={"wiki_page": page_title},
                headers=headers
            )
            
            # Handle both single result and list
            if isinstance(data, list) and len(data) > 0:
                source = data[0]
            elif isinstance(data, dict) and data.get("moltbook_id"):
                source = data
            else:
                return None
            
            if source.get("moltbook_id"):
                return {
                    "moltbook_id": source["moltbook_id"],
                    "moltbook_url": source.get("moltbook_url"),
                    "author": source.get("author")
                }
        except Exception as e:
            logger.error(f"Failed to lookup source for {page_title}: {e}")
        
        return None
    
    def lookup_all_sources(self):
        """Get all source mappings from the API.
        
        Returns:
            List of source records
        """
        headers = {}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        
        try:
            data = http.get(
                f"{self.api_base}/sources",
                headers=headers
            )
            
            if isinstance(data, list):
                return data
            elif isinstance(data, dict) and "sources" in data:
                return data["sources"]
        except Exception as e:
            logger.error(f"Failed to fetch all sources: {e}")
        
        return []
    
    def parse_from_content(self, wiki_content):
        """Fallback: parse Moltbook URL from wiki article content.
        
        Args:
            wiki_content: Raw wikitext content
            
        Returns:
            Dict with moltbook_id, moltbook_url or None
        """
        if not wiki_content:
            return None
        
        # UUID pattern for post IDs
        uuid_pattern = r'[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}'
        hex_pattern = r'[a-f0-9]{8,}'
        
        # Multiple patterns to try (most specific first)
        patterns = [
            # Direct post URL: moltbook.com/post/{uuid}
            (r'moltbook\.com/post/(' + uuid_pattern + r')', 'direct'),
            # Standard URL: moltbook.com/m/{submolt}/comments/{id}
            (r'moltbook\.com/m/([^/\s\]]+)/comments/(' + uuid_pattern + r')', 'submolt'),
            (r'moltbook\.com/m/([^/\s\]]+)/comments/(' + hex_pattern + r')', 'submolt'),
            # Post URL: moltbook.com/m/{submolt}/post/{id}  
            (r'moltbook\.com/m/([^/\s\]]+)/post/(' + uuid_pattern + r')', 'submolt'),
            (r'moltbook\.com/m/([^/\s\]]+)/post/(' + hex_pattern + r')', 'submolt'),
            # User post: moltbook.com/u/{user}/post/{id}
            (r'moltbook\.com/u/([^/\s\]]+)/post/(' + uuid_pattern + r')', 'user'),
            (r'moltbook\.com/u/([^/\s\]]+)/post/(' + hex_pattern + r')', 'user'),
        ]
        
        for pattern, pattern_type in patterns:
            match = re.search(pattern, wiki_content, re.IGNORECASE)
            if match:
                groups = match.groups()
                if pattern_type == 'direct':
                    post_id = groups[0]
                    url = f"https://moltbook.com/post/{post_id}"
                    return {
                        "moltbook_id": post_id,
                        "moltbook_url": url,
                        "author": None
                    }
                elif len(groups) == 2:
                    context, post_id = groups
                    if pattern_type == 'submolt':
                        url = f"https://moltbook.com/m/{context}/comments/{post_id}"
                    else:
                        url = f"https://moltbook.com/u/{context}/post/{post_id}"
                    return {
                        "moltbook_id": post_id,
                        "moltbook_url": url,
                        "author": None
                    }
        
        return None
    
    def find_source(self, page_title, wiki_content=None):
        """Find Moltbook source using all available methods.
        
        Args:
            page_title: Wiki article title
            wiki_content: Optional article content for fallback parsing
            
        Returns:
            Dict with moltbook_id, moltbook_url, author or None
        """
        # Try API lookup first
        source = self.lookup_by_wiki_page(page_title)
        if source:
            logger.info(f"Found source via API for {page_title}: {source['moltbook_id']}")
            return source
        
        # Fallback to content parsing
        if wiki_content:
            source = self.parse_from_content(wiki_content)
            if source:
                logger.info(f"Found source via content parse for {page_title}: {source['moltbook_id']}")
                return source
        
        logger.debug(f"No source found for {page_title}")
        return None


def main():
    """CLI entry point for testing."""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s'
    )
    
    parser = argparse.ArgumentParser(description='Lookup Moltbook sources')
    parser.add_argument('--page', type=str, help='Wiki page title to lookup')
    parser.add_argument('--all', action='store_true', help='List all sources')
    parser.add_argument('--parse', type=str, help='Parse content string for Moltbook URLs')
    args = parser.parse_args()
    
    lookup = SourceLookup()
    
    if args.parse:
        result = lookup.parse_from_content(args.parse)
        print(f"Parsed result: {result}")
    elif args.all:
        sources = lookup.lookup_all_sources()
        print(f"Found {len(sources)} sources:")
        for src in sources[:20]:  # Limit output
            print(f"  - {src.get('wiki_page', 'unknown')}: {src.get('moltbook_id', 'unknown')}")
        if len(sources) > 20:
            print(f"  ... and {len(sources) - 20} more")
    elif args.page:
        result = lookup.lookup_by_wiki_page(args.page)
        print(f"Lookup result: {result}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
