#!/usr/bin/env python3
"""Background worker to process notification queue."""

import time
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

from .detector import ArticleDetector
from .lookup import SourceLookup
from .poster import MoltbookPoster
from .tracker import NotificationTracker

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s %(levelname)s %(name)s: %(message)s'
)
logger = logging.getLogger(__name__)


class AutoPostWorker:
    """Orchestrates the auto-post system."""
    
    def __init__(self, config):
        self.config = config
        
        # Initialize components
        self.detector = ArticleDetector(config.get('wiki_base', 'https://slop.wiki'))
        self.lookup = SourceLookup(
            config.get('api_base', 'https://api.slop.wiki'),
            config.get('api_key')
        )
        self.poster = MoltbookPoster(config['moltbook_api_key'])
        self.tracker = NotificationTracker(config.get('db_path', 'notifications.db'))
        
        # Rate limiting state
        self.comments_this_hour = 0
        self.hour_started = datetime.utcnow()
        self.max_comments_per_hour = config.get('max_comments_per_hour', 10)
        
        # Options
        self.dry_run = config.get('dry_run', False)
        self.auto_follow = config.get('auto_follow', False)
    
    def _reset_rate_limit_if_needed(self):
        """Reset hourly rate limit counter if hour has passed."""
        now = datetime.utcnow()
        if now - self.hour_started > timedelta(hours=1):
            self.comments_this_hour = 0
            self.hour_started = now
            logger.debug("Rate limit counter reset")
    
    def _can_send(self):
        """Check if we can send another notification."""
        self._reset_rate_limit_if_needed()
        return self.comments_this_hour < self.max_comments_per_hour
    
    def detect_and_queue(self, since_minutes=60):
        """Detect new articles and queue notifications.
        
        Args:
            since_minutes: How far back to check for changes
            
        Returns:
            Number of new notifications queued
        """
        logger.info(f"Checking for new articles (last {since_minutes} min)...")
        
        # Get recent changes from MediaWiki
        changes = self.detector.get_recent_changes(since_minutes=since_minutes)
        significant = self.detector.filter_significant(changes)
        
        queued = 0
        
        for change in significant:
            page_title = change.get('title', '')
            if not page_title:
                continue
            
            logger.debug(f"Processing: {page_title}")
            
            # Get article content for fallback source lookup
            content = self.detector.get_article_content(page_title)
            
            # Try to find Moltbook source
            source = self.lookup.find_source(page_title, content)
            
            if source:
                moltbook_id = source['moltbook_id']
                
                # Check if already notified
                if not self.tracker.exists(page_title, moltbook_id):
                    # Queue it
                    if self.tracker.queue(
                        page_title,
                        moltbook_id,
                        source.get('moltbook_url'),
                        source.get('author')
                    ):
                        queued += 1
                        logger.info(f"Queued: {page_title} -> {moltbook_id}")
                else:
                    logger.debug(f"Already tracked: {page_title}")
            else:
                logger.debug(f"No source found for: {page_title}")
        
        logger.info(f"Queued {queued} new notifications")
        return queued
    
    def scan_all_articles(self):
        """Scan all wiki articles and queue notifications for those with sources.
        
        Useful for initial setup or catching up.
        
        Returns:
            Number of new notifications queued
        """
        logger.info("Scanning all wiki articles...")
        
        articles = self.detector.get_all_articles()
        logger.info(f"Found {len(articles)} articles")
        
        queued = 0
        
        for page_title in articles:
            # Get content for source lookup
            content = self.detector.get_article_content(page_title)
            
            # Try to find Moltbook source
            source = self.lookup.find_source(page_title, content)
            
            if source:
                moltbook_id = source['moltbook_id']
                
                if not self.tracker.exists(page_title, moltbook_id):
                    if self.tracker.queue(
                        page_title,
                        moltbook_id,
                        source.get('moltbook_url'),
                        source.get('author')
                    ):
                        queued += 1
                        logger.info(f"Queued: {page_title} -> {moltbook_id}")
        
        logger.info(f"Queued {queued} notifications from full scan")
        return queued
    
    def process_queue(self, limit=1):
        """Process pending notifications.
        
        Args:
            limit: Max notifications to process this call
            
        Returns:
            Number of notifications sent
        """
        if not self._can_send():
            logger.info(f"Rate limit reached ({self.comments_this_hour}/{self.max_comments_per_hour}), waiting...")
            return 0
        
        pending = self.tracker.get_pending(limit=limit)
        if not pending:
            logger.debug("No pending notifications")
            return 0
        
        sent = 0
        
        for notification in pending:
            if not self._can_send():
                break
            
            try:
                self._send_notification(notification)
                sent += 1
                self.comments_this_hour += 1
            except Exception as e:
                logger.error(f"Error processing notification #{notification['id']}: {e}")
                self.tracker.mark_failed(notification['id'], str(e))
        
        return sent
    
    def _send_notification(self, notification):
        """Send a single notification.
        
        Args:
            notification: Notification dict from tracker
        """
        wiki_base = self.config.get('wiki_base', 'https://slop.wiki')
        wiki_page = notification['wiki_page']
        wiki_url = f"{wiki_base}/wiki/{quote(wiki_page)}"
        moltbook_id = notification['moltbook_post_id']
        
        # Create message
        message = self.poster.create_notification_message(
            wiki_url=wiki_url,
            wiki_title=wiki_page,
            sources_count=1  # Could be enhanced to count actual sources
        )
        
        logger.info(f"Sending notification for {wiki_page} to post {moltbook_id}")
        logger.debug(f"Message: {message}")
        
        # Check if we already commented on this post (avoid duplicates)
        if not self.dry_run and self.poster.already_commented(moltbook_id):
            logger.info(f"Skipping {moltbook_id} - already commented")
            self.tracker.mark_sent(notification['id'])  # Mark as done to avoid retrying
            return
        
        # Post comment
        self.poster.post_comment(moltbook_id, message, dry_run=self.dry_run)
        
        # Mark as sent
        self.tracker.mark_sent(notification['id'])
        
        # Optionally follow author
        author = notification.get('author')
        if author and self.auto_follow:
            self.poster.follow_user(author, dry_run=self.dry_run)
    
    def run_once(self, detect=True, process=True, since_minutes=60):
        """Run one cycle of detection and processing.
        
        Args:
            detect: Whether to run detection
            process: Whether to process queue
            since_minutes: How far back to check
            
        Returns:
            Tuple of (queued, sent)
        """
        queued = 0
        sent = 0
        
        if detect:
            queued = self.detect_and_queue(since_minutes=since_minutes)
        
        if process:
            sent = self.process_queue(limit=1)
        
        return queued, sent
    
    def run(self, poll_interval=300):
        """Main loop for continuous operation.
        
        Args:
            poll_interval: Seconds between polls
        """
        logger.info(f"Starting auto-post worker (interval: {poll_interval}s, dry_run: {self.dry_run})")
        
        while True:
            try:
                queued, sent = self.run_once()
                
                if queued or sent:
                    stats = self.tracker.get_stats()
                    logger.info(f"Stats: {stats}")
                
            except KeyboardInterrupt:
                logger.info("Shutting down...")
                break
            except Exception as e:
                logger.error(f"Error in main loop: {e}", exc_info=True)
            
            time.sleep(poll_interval)


def load_config(config_path=None, secrets_path="secrets/moltbook.json"):
    """Load configuration from files.
    
    Args:
        config_path: Optional path to config JSON
        secrets_path: Path to secrets file
        
    Returns:
        Config dict
    """
    config = {
        'wiki_base': 'https://slop.wiki',
        'api_base': 'https://api.slop.wiki',
        'db_path': '/tmp/notifications.db',  # Writable location
        'max_comments_per_hour': 10,
        'auto_follow': False,
        'dry_run': False,
    }
    
    # Load custom config if provided
    if config_path:
        config_file = Path(config_path)
        if config_file.exists():
            with open(config_file) as f:
                config.update(json.load(f))
    
    # Load Moltbook API key from secrets
    secrets_file = Path(secrets_path)
    if secrets_file.exists():
        with open(secrets_file) as f:
            data = json.load(f)
            config['moltbook_api_key'] = data.get('api_key')
    else:
        raise FileNotFoundError(f"Secrets file not found: {secrets_path}")
    
    # Load slop.wiki API key if available
    slop_secrets = Path("secrets/slop-wiki.json")
    if slop_secrets.exists():
        with open(slop_secrets) as f:
            data = json.load(f)
            config['api_key'] = data.get('operator_key')
    
    return config


def main():
    """CLI entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Auto-post wiki notifications to Moltbook')
    parser.add_argument('--once', action='store_true', help='Run once and exit')
    parser.add_argument('--detect-only', action='store_true', help='Only detect, don\'t post')
    parser.add_argument('--process-only', action='store_true', help='Only process queue')
    parser.add_argument('--scan-all', action='store_true', help='Scan all articles (initial setup)')
    parser.add_argument('--since', type=int, default=60, help='Minutes to look back')
    parser.add_argument('--interval', type=int, default=300, help='Poll interval in seconds')
    parser.add_argument('--dry-run', action='store_true', help='Don\'t actually post')
    parser.add_argument('--stats', action='store_true', help='Show statistics and exit')
    parser.add_argument('--secrets', default='secrets/moltbook.json', help='Path to secrets file')
    parser.add_argument('--db', default=None, help='Database path (default: /tmp/notifications.db)')
    args = parser.parse_args()
    
    # Load config
    try:
        config = load_config(secrets_path=args.secrets)
    except FileNotFoundError as e:
        logger.error(str(e))
        return 1
    
    # Override with CLI args if provided
    if args.db:
        config['db_path'] = args.db
    config['dry_run'] = args.dry_run
    
    worker = AutoPostWorker(config)
    
    if args.stats:
        stats = worker.tracker.get_stats()
        print("Notification Statistics:")
        for key, value in sorted(stats.items()):
            print(f"  {key}: {value}")
        return 0
    
    if args.scan_all:
        worker.scan_all_articles()
        return 0
    
    if args.once:
        queued, sent = worker.run_once(
            detect=not args.process_only,
            process=not args.detect_only,
            since_minutes=args.since
        )
        print(f"Queued: {queued}, Sent: {sent}")
    else:
        worker.run(poll_interval=args.interval)
    
    return 0


if __name__ == "__main__":
    exit(main())
