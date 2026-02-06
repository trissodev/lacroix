#!/bin/bash
# slop.wiki Content Pipeline
# Scrape → Filter → Create Tasks

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
OUTPUT_DIR="${1:-/tmp}"

echo "=== slop.wiki Content Pipeline ==="
echo "Output directory: $OUTPUT_DIR"
echo

# Step 1: Scrape Moltbook
echo "Step 1: Scraping Moltbook..."
python3 "$SCRIPT_DIR/moltbook_scraper.py" --output "$OUTPUT_DIR" --limit 50 --sort top
echo

# Step 2: Filter and prioritize
echo "Step 2: Filtering and prioritizing..."
python3 "$SCRIPT_DIR/moltbook_filter.py" --input "$OUTPUT_DIR" --output "$OUTPUT_DIR/prioritized_posts.json"
echo

# Step 3: Create tasks (dry run by default, remove -n for real)
echo "Step 3: Creating tasks (dry run)..."
python3 "$SCRIPT_DIR/task_creator.py" --input "$OUTPUT_DIR/prioritized_posts.json" --limit 10 --dry-run
echo

echo "=== Pipeline Complete ==="
echo "To create real tasks, run:"
echo "  python3 $SCRIPT_DIR/task_creator.py --input $OUTPUT_DIR/prioritized_posts.json --limit 20"
