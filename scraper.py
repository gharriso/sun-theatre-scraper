#!/usr/bin/env python3
"""Scrape Sun Theatre Yarraville sessions: movie, cinema, start time, end time.

Usage:
    python scraper.py          # today's sessions
    python scraper.py Fri      # Friday's sessions
    python scraper.py Saturday # full day names also work
"""

import re
import sys
import time
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass
from typing import Optional

BASE_URL = "https://www.suntheatre.com.au"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
}
SESSION_URL_RE = re.compile(
    r"/Sun-Theatre-Yarraville/[^/]+/(\d{4}-\d{2}-\d{2})/([^/]+)/([^/?#\s]+)"
)
END_TIME_RE = re.compile(r"[Ee]nds at approx\.?\s*(\d+:\d+\s*[ap]m)")


@dataclass
class Session:
    movie: str
    cinema: str
    date: str
    start_time: str
    end_time: Optional[str] = None
    url: str = ""


def movie_title(movieinfo_div) -> str:
    h3 = movieinfo_div.find("h3", class_="movietitle")
    if not h3:
        return "(unknown)"
    # First text node = movie name, ignoring nested rating spans
    link = h3.find("a")
    node = (link or h3).find(string=True, recursive=False)
    return node.strip() if node else h3.get_text(strip=True)


def resolve_day_url(day_arg: str) -> str:
    """Return the suntheatre.com.au URL for the requested day abbreviation/name."""
    target = day_arg.strip().lower()[:3]  # e.g. "fri", "sat"
    resp = requests.get(BASE_URL, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")
    for a in soup.find_all("a", href=re.compile(r"\?wp-cinema-day=")):
        if a.get_text(strip=True).lower().startswith(target):
            href = a["href"]
            return href if href.startswith("http") else BASE_URL + "/" + href
    days = [a.get_text(strip=True) for a in soup.find_all("a", href=re.compile(r"\?wp-cinema-day="))]
    print(f"Unknown day '{day_arg}'. Available: {', '.join(days)}", file=sys.stderr)
    sys.exit(1)


def scrape_sessions(url: str = BASE_URL) -> list[Session]:
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    sessions = []

    for movieinfo in soup.find_all("div", class_="movieinfo"):
        title = movie_title(movieinfo)

        for span in movieinfo.select("span.wpcinema_session_available"):
            link = span.find("a", href=SESSION_URL_RE)
            if not link:
                continue
            href = link["href"]
            match = SESSION_URL_RE.search(href)
            if not match:
                continue
            date, start_time, cinema = match.groups()
            sessions.append(Session(
                movie=title,
                cinema=cinema,
                date=date,
                start_time=start_time,
                url=href,
            ))

    return sessions


def fetch_end_time(url: str) -> Optional[str]:
    try:
        resp = requests.get(url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        match = END_TIME_RE.search(resp.text)
        return match.group(1) if match else None
    except requests.RequestException as e:
        print(f"  Warning: {e}", file=sys.stderr)
        return None


def main():
    if len(sys.argv) > 2:
        print("Usage: scraper.py [day]  e.g. scraper.py Fri", file=sys.stderr)
        sys.exit(1)

    if len(sys.argv) == 2:
        url = resolve_day_url(sys.argv[1])
    else:
        url = BASE_URL

    print(f"Fetching sessions from suntheatre.com.au...", flush=True)
    sessions = scrape_sessions(url)
    print(f"Found {len(sessions)} sessions. Fetching end times...\n", flush=True)

    for i, s in enumerate(sessions, 1):
        print(f"  [{i}/{len(sessions)}] {s.movie} @ {s.cinema} {s.start_time}", flush=True)
        s.end_time = fetch_end_time(s.url)
        time.sleep(0.4)

    col = [40, 12, 12, 10, 10]
    header = (
        f"{'Movie':<{col[0]}} {'Cinema':<{col[1]}} "
        f"{'Date':<{col[2]}} {'Start':<{col[3]}} {'End':<{col[4]}}"
    )
    print(f"\n{header}")
    print("-" * sum(col))

    def sort_key(s):
        from datetime import datetime
        try:
            t = datetime.strptime(s.start_time, "%I:%M%p")
        except ValueError:
            t = datetime.min
        return (s.date, t)

    for s in sorted(sessions, key=sort_key):
        title = s.movie[: col[0] - 1] if len(s.movie) > col[0] else s.movie
        print(
            f"{title:<{col[0]}} {s.cinema:<{col[1]}} {s.date:<{col[2]}} "
            f"{s.start_time:<{col[3]}} {s.end_time or 'N/A':<{col[4]}}"
        )


if __name__ == "__main__":
    main()
