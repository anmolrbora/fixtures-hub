"""Build RFC 5545 .ics calendar feeds from normalized fixture data.

Ported from football-fixtures-calendar-sync: stable ESPN match ids as
UIDs (reschedules update in place), deterministic output (no run
timestamps), 75-octet line folding.
"""

import datetime


def escape(text):
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def fold(line):
    out = []
    while len(line.encode("utf-8")) > 75:
        cut = 75
        while cut > 0:
            try:
                head = line.encode("utf-8")[:cut].decode("utf-8")
                break
            except UnicodeDecodeError:
                cut -= 1
        out.append(head)
        line = " " + line[len(head):]
    out.append(line)
    return "\r\n".join(out)


def to_stamp(iso_date):
    # 2026-08-23T15:30:00Z -> 20260823T153000Z
    return iso_date.replace("-", "").replace(":", "")


def add_hours(stamp, hours):
    dt = datetime.datetime.strptime(stamp, "%Y%m%dT%H%M%SZ")
    dt += datetime.timedelta(hours=hours)
    return dt.strftime("%Y%m%dT%H%M%SZ")


def build_calendar(team_name, fixtures, domain):
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        f"PRODID:-//{domain}//fixtures//EN",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        f"X-WR-CALNAME:{escape(team_name)}",
        f"X-WR-CALDESC:{escape(team_name)} fixtures — auto-updated",
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H",
        "X-PUBLISHED-TTL:PT6H",
    ]
    for fx in fixtures:
        summary = f"⚽ {fx['home']} vs {fx['away']}"
        if not fx["time_valid"]:
            summary += " (time TBC)"
        description = fx["competition_name"]
        if not fx["time_valid"]:
            description += " — kickoff time not yet confirmed"
        location = ", ".join(p for p in (fx["venue"], fx["city"]) if p)
        start = to_stamp(fx["date"])
        end = add_hours(start, 2)
        lines += [
            "BEGIN:VEVENT",
            # fixed UID host: changing the site domain must not change UIDs,
            # or every subscriber's calendar would duplicate all events
            f"UID:espn-{fx['id']}@fixtures-hub",
            f"DTSTAMP:{start}",
            f"DTSTART:{start}",
            f"DTEND:{end}",
            f"SUMMARY:{escape(summary)}",
            f"DESCRIPTION:{escape(description)}",
        ]
        if location:
            lines.append(f"LOCATION:{escape(location)}")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(line) for line in lines) + "\r\n"
