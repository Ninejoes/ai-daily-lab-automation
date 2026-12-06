#!/usr/bin/env python3
"""CLI entrypoint for AI Daily Lab Facebook Automation."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> None:
    parser = argparse.ArgumentParser(description="AI Daily Lab Facebook Automation Engine")
    parser.add_argument(
        "--mode",
        choices=["photo-news", "photo-prompt", "reel", "reply-comments"],
        default="photo-news",
        help="Execution mode",
    )
    parser.add_argument("--topic", type=str, default=None, help="Optional custom AI topic")
    parser.add_argument("--output", "-o", type=Path, default=None, help="Output file path")
    parser.add_argument("--publish", action="store_true", help="Publish directly to Facebook Page")
    parser.add_argument("--dry-run", action="store_true", help="Dry run for reply-comments")
    args = parser.parse_args()

    # Lazy imports keep reply-comments lightweight (requests-only, no PIL/numpy/edge-tts needed)
    if args.mode == "reply-comments":
        from engine.comment_responder import process_pending_facebook_comments

        res = process_pending_facebook_comments(dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    from engine.pipeline import run_publish_pipeline

    res = run_publish_pipeline(
        mode=args.mode,
        topic_prompt=args.topic.strip() if args.topic else None,
        output_path=args.output,
        publish=args.publish,
    )
    print("=" * 60)
    print(f"[AI DAILY LAB COMPLETE: {res['mode']}]")
    print(f"Title: {res['title']}")
    print(f"File: {res['output_path']} ({int(res['size']):,} bytes)")
    if res["mode"] == "reel":
        print(f"Duration: {res['duration']}")
    print(f"Facebook: {res['facebook']}")
    print("=" * 60)


if __name__ == "__main__":
    main()
