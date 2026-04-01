#!/usr/bin/env python3
"""
Interactive AI coach — ask questions about your recent Garmin activities.

Usage:  python garmin_chat.py [--days N]

Run garmin_sync.py first to populate activity data.
"""

import argparse
import json
import os
import readline  # noqa: F401  enables arrow keys / history in input()
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv()

DATA_DIR = Path("activity_data")
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_recent_activities(n: int = 7) -> list[dict]:
    """Return the N most-recent activity files, newest first."""
    files = sorted(DATA_DIR.glob("*.json"), reverse=True)[:n]
    if not files:
        return []
    return [json.loads(f.read_text()) for f in files]


def activity_one_liner(act: dict) -> str:
    a = act.get("activity", {})
    date = a.get("startTimeLocal", "")[:10]
    name = a.get("activityName", "Activity")
    mins = a.get("duration", 0) / 60
    km = a.get("distance", 0) / 1000
    avg_hr = a.get("averageHR", "—")
    cal = a.get("calories", "—")
    return f"{date}  {name:<30}  {mins:>4.0f} min  {km:>6.2f} km  HR {avg_hr}  {cal} cal"


# ---------------------------------------------------------------------------
# System prompt
# ---------------------------------------------------------------------------

def build_system_prompt(activities: list[dict]) -> str:
    lines = [activity_one_liner(a) for a in activities]
    recent_table = "\n".join(lines) or "No recent activities"

    latest_json = json.dumps(activities[0], indent=2, default=str) if activities else "{}"

    return f"""You are a knowledgeable personal fitness coach and sports scientist.
You have access to the user's recent Garmin Connect data shown below.

## Recent Activities ({len(activities)} most recent)
{recent_table}

## Latest Activity — Full Data
{latest_json}

Analyse the data carefully when answering. Reference specific numbers and dates.
Be conversational, motivating, and practical."""


# ---------------------------------------------------------------------------
# Chat loop
# ---------------------------------------------------------------------------

def chat(days: int = 7) -> None:
    print("Loading recent Garmin activity data…")

    activities = load_recent_activities(days)
    if not activities:
        print(
            "No activity data found in ./activity_data/\n"
            "Run  python garmin_sync.py  first to download your activities."
        )
        return

    latest = activities[0].get("activity", {})
    print(f"✓  Loaded {len(activities)} activities.")
    print(f"   Latest: {latest.get('activityName')}  on  {latest.get('startTimeLocal','')[:10]}")

    # Show pre-generated insights if available
    if daily_insights := activities[0].get("ai_insights"):
        print("\n" + "=" * 60)
        print("DAILY INSIGHTS  (generated at sync time)")
        print("=" * 60)
        print(daily_insights)
        print("=" * 60)

    claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    system = build_system_prompt(activities)
    messages: list[dict] = []

    print("\nAsk anything about your workouts — type 'quit' to exit.\n")

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not user_input:
            continue
        if user_input.lower() in ("quit", "exit", "q", ":q"):
            print("Goodbye!")
            break

        messages.append({"role": "user", "content": user_input})
        print("Coach: ", end="", flush=True)

        response_text = ""
        try:
            with claude.messages.stream(
                model="claude-opus-4-6",
                max_tokens=1024,
                system=system,
                messages=messages,
            ) as stream:
                for text in stream.text_stream:
                    print(text, end="", flush=True)
                    response_text += text
        except anthropic.APIError as exc:
            print(f"\n[API error: {exc}]")
            messages.pop()  # remove the failed user message
            continue

        print("\n")
        messages.append({"role": "assistant", "content": response_text})


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Chat with your Garmin activity coach")
    parser.add_argument(
        "--days", type=int, default=7, help="Number of recent activities to load (default: 7)"
    )
    args = parser.parse_args()
    chat(days=args.days)


if __name__ == "__main__":
    main()
