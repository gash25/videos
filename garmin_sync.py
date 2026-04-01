#!/usr/bin/env python3
"""
Nightly Garmin activity sync with AI-powered insights.

Cron usage:  0 2 * * * /path/to/venv/bin/python /path/to/garmin_sync.py
"""

import json
import logging
import os
from datetime import datetime
from pathlib import Path

import anthropic
import garminconnect
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("garmin_sync.log"),
    ],
)
log = logging.getLogger(__name__)

DATA_DIR = Path("activity_data")
DATA_DIR.mkdir(exist_ok=True)

TOKEN_DIR = Path(".garth_tokens")

GARMIN_EMAIL = os.environ.get("GARMIN_EMAIL", "")
GARMIN_PASSWORD = os.environ.get("GARMIN_PASSWORD", "")
ANTHROPIC_API_KEY = os.environ["ANTHROPIC_API_KEY"]


# ---------------------------------------------------------------------------
# Garmin auth
# ---------------------------------------------------------------------------

def get_garmin_client() -> garminconnect.Garmin:
    """Log into Garmin Connect, reusing saved tokens when available."""
    if TOKEN_DIR.exists():
        try:
            garmin = garminconnect.Garmin(tokenstore=str(TOKEN_DIR))
            garmin.login()
            log.info("Logged in with saved tokens")
            return garmin
        except Exception as exc:
            log.warning("Saved tokens failed (%s), re-authenticating", exc)

    if not GARMIN_EMAIL or not GARMIN_PASSWORD:
        raise EnvironmentError(
            "GARMIN_EMAIL and GARMIN_PASSWORD must be set in .env for first-time login"
        )

    garmin = garminconnect.Garmin(GARMIN_EMAIL, GARMIN_PASSWORD)
    garmin.login()
    TOKEN_DIR.mkdir(exist_ok=True)
    garmin.garth.dump(str(TOKEN_DIR))
    log.info("Logged in with credentials, tokens saved to %s", TOKEN_DIR)
    return garmin


# ---------------------------------------------------------------------------
# Activity data fetching
# ---------------------------------------------------------------------------

def _safe(fn, *args, label="", **kwargs):
    """Call fn(*args, **kwargs), returning None on error."""
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        log.debug("Could not fetch %s: %s", label, exc)
        return None


def fetch_latest_activity(client: garminconnect.Garmin) -> dict:
    """Download the most recent activity with all available metrics."""
    activities = client.get_activities(0, 1)
    if not activities:
        raise ValueError("No activities found on Garmin Connect")

    activity = activities[0]
    activity_id = activity["activityId"]
    log.info(
        "Fetching activity: %s (ID: %s)",
        activity.get("activityName"),
        activity_id,
    )

    return {
        "activity": activity,
        "details": _safe(client.get_activity_details, activity_id, label="details"),
        "splits": _safe(client.get_activity_splits, activity_id, label="splits"),
        "hr_zones": _safe(
            client.get_activity_hr_in_timezones, activity_id, label="hr_zones"
        ),
        "weather": _safe(client.get_activity_weather, activity_id, label="weather"),
        "synced_at": datetime.now().isoformat(),
    }


# ---------------------------------------------------------------------------
# AI insights
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are an expert fitness coach and sports scientist.
Analyse Garmin activity data and deliver actionable, personalised insights.
Be specific, data-driven, encouraging, and honest."""


def generate_insights(data: dict) -> str:
    """Stream Claude's analysis of the activity data."""
    activity_json = json.dumps(data, indent=2, default=str)

    prompt = f"""Here is my latest Garmin activity data:

{activity_json}

Please provide:
1. **Performance Summary** — key metrics and notable observations
2. **Training Load** — effort level, heart-rate zone distribution, fitness impact
3. **Recovery Recommendation** — how much rest this workout needs
4. **Top 3 Insights** — the most important takeaways
5. **Tomorrow's Recommendation** — ideal next session (or rest)

Be specific and reference actual numbers from the data."""

    claude = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    insights_parts: list[str] = []

    with claude.messages.stream(
        model="claude-opus-4-6",
        max_tokens=2048,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
    ) as stream:
        for text in stream.text_stream:
            print(text, end="", flush=True)
            insights_parts.append(text)

    print()  # trailing newline
    return "".join(insights_parts)


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_activity(data: dict, insights: str) -> Path:
    activity_date = (
        data["activity"].get("startTimeLocal", datetime.now().isoformat())[:10]
    )
    activity_id = data["activity"]["activityId"]
    out_file = DATA_DIR / f"{activity_date}_{activity_id}.json"

    with open(out_file, "w") as f:
        json.dump({**data, "ai_insights": insights}, f, indent=2, default=str)

    log.info("Saved activity + insights → %s", out_file)
    return out_file


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    log.info("=== Garmin nightly sync started ===")

    garmin = get_garmin_client()
    data = fetch_latest_activity(garmin)

    activity = data["activity"]
    print(f"\nActivity: {activity.get('activityName')}  |  "
          f"{activity.get('startTimeLocal', '')[:10]}\n")
    print("=" * 60)
    print("AI INSIGHTS")
    print("=" * 60 + "\n")

    insights = generate_insights(data)
    out_file = save_activity(data, insights)

    print(f"\n✓  Saved to {out_file}")
    log.info("=== Sync complete ===")


if __name__ == "__main__":
    main()
