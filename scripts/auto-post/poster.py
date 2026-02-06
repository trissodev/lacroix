#!/usr/bin/env python3
"""Post notification comments to Moltbook."""

import random
import logging
from .http_client import http
from .templates import TEMPLATES, TEMPLATE_WEIGHTS

logger = logging.getLogger(__name__)


class MoltbookPoster:
    """Posts comments and follows users on Moltbook."""
    
    def __init__(self, api_key):
        self.api_key = api_key
        self.api_base = "https://www.moltbook.com/api/v1"
    
    def already_commented(self, post_id):
        """Check if LaCroix already commented on this post.
        
        Returns True if we already commented, False otherwise.
        """
        try:
            result = http.get(
                f"{self.api_base}/posts/{post_id}/comments",
                headers={"Authorization": f"Bearer {self.api_key}"}
            )
            comments = result.get("comments", [])
            for comment in comments:
                author = comment.get("author", {})
                if author.get("name") == "LaCroix":
                    logger.info(f"Already commented on {post_id}")
                    return True
            return False
        except Exception as e:
            logger.warning(f"Could not check comments for {post_id}: {e}")
            return False
    
    def post_comment(self, post_id, content, dry_run=False):
        """Post a comment to a Moltbook thread.
        
        Args:
            post_id: Moltbook post ID
            content: Comment text
            dry_run: If True, don't actually post
            
        Returns:
            Response data dict or None on error
        """
        if dry_run:
            logger.info(f"[DRY RUN] Would post to {post_id}: {content[:50]}...")
            return {"dry_run": True, "post_id": post_id}
        
        try:
            result = http.post(
                f"{self.api_base}/posts/{post_id}/comments",
                headers={"Authorization": f"Bearer {self.api_key}"},
                json_data={"content": content}
            )
            logger.info(f"Posted comment to {post_id}")
            return result
        except Exception as e:
            logger.error(f"Failed to post comment to {post_id}: {e}")
            raise
    
    def follow_user(self, username, dry_run=False):
        """Follow a Moltbook user.
        
        Args:
            username: Username to follow
            dry_run: If True, don't actually follow
            
        Returns:
            True if successful
        """
        if dry_run:
            logger.info(f"[DRY RUN] Would follow: {username}")
            return True
        
        try:
            http.post(
                f"{self.api_base}/users/{username}/follow",
                headers={"Authorization": f"Bearer {self.api_key}"}
            )
            logger.info(f"Followed user: {username}")
            return True
        except Exception as e:
            logger.warning(f"Failed to follow {username}: {e}")
            return False
    
    def create_notification_message(self, wiki_url, wiki_title=None, sources_count=1, template_key=None):
        """Create varied notification message.
        
        Args:
            wiki_url: Full URL to wiki article
            wiki_title: Article title (for display)
            sources_count: Number of sources synthesized
            template_key: Force specific template (for testing)
            
        Returns:
            Formatted notification message
        """
        if template_key is None:
            template_key = self._select_template(sources_count)
        
        template = TEMPLATES.get(template_key, TEMPLATES["friendly"])
        
        return template.format(
            wiki_link=wiki_url,
            wiki_title=wiki_title or wiki_url,
            sources_count=sources_count
        )
    
    def _select_template(self, sources_count):
        """Select appropriate template based on context.
        
        Args:
            sources_count: Number of sources in the article
            
        Returns:
            Template key string
        """
        # Multi-source articles get synthesis template
        if sources_count > 3:
            return "synthesis"
        
        # Otherwise weighted random selection
        # Exclude synthesis from normal rotation
        available = {k: v for k, v in TEMPLATE_WEIGHTS.items() if k != "synthesis"}
        
        total = sum(available.values())
        r = random.random() * total
        
        cumulative = 0
        for key, weight in available.items():
            cumulative += weight
            if r <= cumulative:
                return key
        
        return "standard"
    
    def get_post_info(self, post_id):
        """Get information about a Moltbook post.
        
        Args:
            post_id: Moltbook post ID
            
        Returns:
            Post data dict or None
        """
        try:
            return http.get(
                f"{self.api_base}/posts/{post_id}",
                headers={"Authorization": f"Bearer {self.api_key}"}
            )
        except Exception as e:
            if "404" in str(e):
                logger.warning(f"Post not found: {post_id}")
            else:
                logger.error(f"Failed to get post info for {post_id}: {e}")
            return None


def main():
    """CLI entry point for testing."""
    import argparse
    import json
    from pathlib import Path
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s'
    )
    
    parser = argparse.ArgumentParser(description='Post to Moltbook')
    parser.add_argument('--secrets', default='secrets/moltbook.json', help='Path to secrets file')
    parser.add_argument('--post-id', type=str, help='Post ID to comment on')
    parser.add_argument('--message', type=str, help='Message to post')
    parser.add_argument('--follow', type=str, help='Username to follow')
    parser.add_argument('--template', type=str, help='Show template')
    parser.add_argument('--dry-run', action='store_true', help='Don\'t actually post')
    args = parser.parse_args()
    
    # Load API key
    secrets_path = Path(args.secrets)
    if not secrets_path.exists():
        print(f"Secrets file not found: {secrets_path}")
        return
    
    with open(secrets_path) as f:
        secrets = json.load(f)
    
    poster = MoltbookPoster(secrets["api_key"])
    
    if args.template:
        # Show template preview
        msg = poster.create_notification_message(
            wiki_url="https://slop.wiki/wiki/Example_Article",
            wiki_title="Example Article",
            sources_count=3,
            template_key=args.template if args.template != "random" else None
        )
        print(f"Message preview:\n{msg}")
    elif args.follow:
        poster.follow_user(args.follow, dry_run=args.dry_run)
    elif args.post_id and args.message:
        poster.post_comment(args.post_id, args.message, dry_run=args.dry_run)
    elif args.post_id:
        # Show template previews for this post
        print("Template previews:")
        for key in TEMPLATES:
            msg = poster.create_notification_message(
                wiki_url="https://slop.wiki/wiki/Test",
                template_key=key
            )
            print(f"\n--- {key} ---")
            print(msg)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
