#!/usr/bin/env python3
"""Track notification status to prevent duplicates."""

import sqlite3
import logging
from datetime import datetime, timedelta
from pathlib import Path
from contextlib import contextmanager

logger = logging.getLogger(__name__)


class NotificationTracker:
    """SQLite-based tracker for notification status."""
    
    def __init__(self, db_path="notifications.db"):
        self.db_path = Path(db_path)
        self._init_db()
    
    def _init_db(self):
        """Initialize the database schema."""
        with self._get_connection() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    wiki_page TEXT NOT NULL,
                    moltbook_post_id TEXT NOT NULL,
                    moltbook_url TEXT,
                    author TEXT,
                    status TEXT DEFAULT 'pending',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    sent_at TIMESTAMP,
                    retry_count INTEGER DEFAULT 0,
                    error TEXT,
                    UNIQUE(wiki_page, moltbook_post_id)
                )
            """)
            
            # Index for efficient lookups
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_status 
                ON notifications(status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_wiki_page 
                ON notifications(wiki_page)
            """)
            conn.commit()
            logger.debug(f"Database initialized at {self.db_path}")
    
    @contextmanager
    def _get_connection(self):
        """Context manager for database connections."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()
    
    def is_notified(self, wiki_page, moltbook_id):
        """Check if already notified for this wiki page + moltbook post.
        
        Args:
            wiki_page: Wiki article title
            moltbook_id: Moltbook post ID
            
        Returns:
            True if already sent, False otherwise
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT status FROM notifications WHERE wiki_page=? AND moltbook_post_id=?",
                (wiki_page, moltbook_id)
            )
            row = cursor.fetchone()
            return row is not None and row["status"] == "sent"
    
    def exists(self, wiki_page, moltbook_id):
        """Check if a notification record exists (any status).
        
        Args:
            wiki_page: Wiki article title  
            moltbook_id: Moltbook post ID
            
        Returns:
            True if record exists
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT 1 FROM notifications WHERE wiki_page=? AND moltbook_post_id=?",
                (wiki_page, moltbook_id)
            )
            return cursor.fetchone() is not None
    
    def queue(self, wiki_page, moltbook_id, moltbook_url=None, author=None):
        """Add to pending queue.
        
        Args:
            wiki_page: Wiki article title
            moltbook_id: Moltbook post ID
            moltbook_url: Full Moltbook URL
            author: Author username
            
        Returns:
            True if added, False if already exists
        """
        with self._get_connection() as conn:
            try:
                conn.execute(
                    """INSERT INTO notifications 
                       (wiki_page, moltbook_post_id, moltbook_url, author)
                       VALUES (?, ?, ?, ?)""",
                    (wiki_page, moltbook_id, moltbook_url, author)
                )
                conn.commit()
                logger.info(f"Queued notification: {wiki_page} -> {moltbook_id}")
                return True
            except sqlite3.IntegrityError:
                logger.debug(f"Already exists: {wiki_page} -> {moltbook_id}")
                return False
    
    def get_pending(self, limit=10):
        """Get pending notifications ordered by creation time.
        
        Args:
            limit: Max notifications to return
            
        Returns:
            List of notification dicts
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM notifications 
                   WHERE status='pending' AND retry_count < 3
                   ORDER BY created_at ASC LIMIT ?""",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def get_recent_sent(self, hours=1):
        """Get notifications sent in the last N hours.
        
        Args:
            hours: How many hours back to look
            
        Returns:
            List of notification dicts
        """
        cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                """SELECT * FROM notifications 
                   WHERE status='sent' AND sent_at > ?
                   ORDER BY sent_at DESC""",
                (cutoff,)
            )
            return [dict(row) for row in cursor.fetchall()]
    
    def count_sent_since(self, hours=1):
        """Count notifications sent in the last N hours.
        
        Args:
            hours: How many hours back to count
            
        Returns:
            Count of sent notifications
        """
        cutoff = (datetime.utcnow() - timedelta(hours=hours)).isoformat()
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE status='sent' AND sent_at > ?",
                (cutoff,)
            )
            return cursor.fetchone()[0]
    
    def mark_sent(self, notification_id):
        """Mark notification as successfully sent.
        
        Args:
            notification_id: Database ID of the notification
        """
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE notifications SET status='sent', sent_at=? WHERE id=?",
                (datetime.utcnow().isoformat(), notification_id)
            )
            conn.commit()
            logger.info(f"Marked sent: notification #{notification_id}")
    
    def mark_failed(self, notification_id, error):
        """Mark notification as failed and increment retry count.
        
        Args:
            notification_id: Database ID of the notification
            error: Error message
        """
        with self._get_connection() as conn:
            conn.execute(
                """UPDATE notifications 
                   SET retry_count = retry_count + 1, error=?
                   WHERE id=?""",
                (str(error), notification_id)
            )
            # Mark as permanently failed after 3 retries
            conn.execute(
                """UPDATE notifications SET status='failed' 
                   WHERE id=? AND retry_count >= 3""",
                (notification_id,)
            )
            conn.commit()
            logger.warning(f"Marked failed: notification #{notification_id}: {error}")
    
    def mark_skipped(self, notification_id, reason="manual skip"):
        """Mark notification as skipped.
        
        Args:
            notification_id: Database ID of the notification
            reason: Reason for skipping
        """
        with self._get_connection() as conn:
            conn.execute(
                "UPDATE notifications SET status='skipped', error=? WHERE id=?",
                (reason, notification_id)
            )
            conn.commit()
            logger.info(f"Marked skipped: notification #{notification_id}: {reason}")
    
    def get_stats(self):
        """Get notification statistics.
        
        Returns:
            Dict with counts by status
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                """SELECT status, COUNT(*) as count 
                   FROM notifications GROUP BY status"""
            )
            stats = {row["status"]: row["count"] for row in cursor.fetchall()}
            
            # Add total
            stats["total"] = sum(stats.values())
            
            # Add sent today
            today = datetime.utcnow().date().isoformat()
            cursor = conn.execute(
                "SELECT COUNT(*) FROM notifications WHERE status='sent' AND DATE(sent_at)=?",
                (today,)
            )
            stats["sent_today"] = cursor.fetchone()[0]
            
            return stats
    
    def get_all(self, limit=100):
        """Get all notifications.
        
        Args:
            limit: Max to return
            
        Returns:
            List of notification dicts
        """
        with self._get_connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM notifications ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
            return [dict(row) for row in cursor.fetchall()]


def main():
    """CLI entry point for testing."""
    import argparse
    
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s %(levelname)s %(message)s'
    )
    
    parser = argparse.ArgumentParser(description='Notification tracker')
    parser.add_argument('--db', default='notifications.db', help='Database path')
    parser.add_argument('--stats', action='store_true', help='Show statistics')
    parser.add_argument('--pending', action='store_true', help='Show pending notifications')
    parser.add_argument('--all', action='store_true', help='Show all notifications')
    parser.add_argument('--add', nargs=2, metavar=('WIKI_PAGE', 'MOLTBOOK_ID'), help='Add test notification')
    args = parser.parse_args()
    
    tracker = NotificationTracker(args.db)
    
    if args.stats:
        stats = tracker.get_stats()
        print("Notification Statistics:")
        for key, value in stats.items():
            print(f"  {key}: {value}")
    elif args.pending:
        pending = tracker.get_pending()
        print(f"Pending notifications ({len(pending)}):")
        for n in pending:
            print(f"  #{n['id']}: {n['wiki_page']} -> {n['moltbook_post_id']}")
    elif args.all:
        all_notifs = tracker.get_all()
        print(f"All notifications ({len(all_notifs)}):")
        for n in all_notifs:
            print(f"  [{n['status']}] {n['wiki_page']} -> {n['moltbook_post_id']}")
    elif args.add:
        wiki_page, moltbook_id = args.add
        success = tracker.queue(wiki_page, moltbook_id)
        print(f"Added: {success}")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
