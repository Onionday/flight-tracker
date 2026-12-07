"""Plain-text emails and sending them through Gmail (or any SMTP server)."""
from __future__ import annotations

import smtplib
from datetime import date
from email.message import EmailMessage

from .benchmark import Candidate
from .models import Fare
from .serpapi import LiveCheck

CITY = {"TYO": "Tokyo", "OSA": "Osaka", "NGO": "Nagoya", "FUK": "Fukuoka",
        "SPK": "Sapporo", "OKA": "Okinawa", "KUL": "Kuala Lumpur", "SIN": "Singapore"}
CAVEAT = ("Prices change fast. Open the link and check the final price before you buy.")


def money(cur: str, amount: int | None) -> str:
    return f"{cur} {amount:,}" if amount is not None else "?"


def trip_line(f: Fare) -> str:
    stops = "nonstop" if f.transfers == 0 else f"{f.transfers} stop(s)"
    return (f"{f.origin_airport} → {CITY.get(f.city, f.city)} ({f.dest_airport}) · "
            f"{f.depart_date:%a %d %b} – {f.return_date:%a %d %b %Y} ({f.stay_days} days) · "
            f"{f.airline or '?'} {stops}")


def format_alert(deals: list[tuple[Candidate, LiveCheck | None]], cur: str) -> tuple[str, str]:
    confirmed = all(lc is not None and lc.confirmed for _, lc in deals)
    cheapest = min(deals, key=lambda d: (d[1].live_price if d[1] and d[1].live_price else d[0].fare.price))
    c0, lc0 = cheapest
    p0 = lc0.live_price if lc0 and lc0.live_price else c0.fare.price
    tag = "" if confirmed else " (unconfirmed – cached price)"
    more = f" +{len(deals) - 1} more" if len(deals) > 1 else ""
    subject = (f"✈️ Flight deal{tag}: {c0.fare.origin_airport} → {CITY.get(c0.fare.city, c0.fare.city)} "
               f"{money(cur, p0)}{more}")
    lines = []
    for c, lc in deals:
        f = c.fare
        lines.append(trip_line(f))
        if lc and lc.confirmed:
            lines.append(f"  Price now: {money(cur, lc.live_price)} on Google Flights "
                         f"(Aviasales showed {money(cur, f.price)})")
            rng = (f"typical {money(cur, lc.typical_range[0])}–{lc.typical_range[1]:,}"
                   if lc.typical_range else "no typical range given")
            lines.append(f"  Google says: {lc.price_level or 'below typical'} — {rng}")
        else:
            lines.append(f"  Price: {money(cur, f.price)} (cached on Aviasales, NOT checked live"
                         f"{': ' + lc.note if lc else ''})")
        if c.benchmark:
            lines.append(f"  Our usual price: {money(cur, c.benchmark)} → "
                         f"{round((c.pct_below or 0) * 100)}% below"
                         + (" · lowest seen since tracking began" if c.reason == "lowest_ever" else ""))
        if lc and lc.google_url:
            lines.append(f"  Google Flights: {lc.google_url}")
        lines.append(f"  Aviasales: {f.link}")
        lines.append("")
    lines.append(CAVEAT)
    return subject, "\n".join(lines)


def format_digest(today: date, best: list[Fare], serp_month: int, serp_cap: int,
                  cur: str) -> tuple[str, str]:
    lines = [f"Cheapest fares seen today ({today:%d %b %Y}), by route and departure month:", ""]
    for f in sorted(best, key=lambda f: (f.origin, f.city, f.depart_month)):
        lines.append(f"  {f.origin} → {CITY.get(f.city, f.city):<8} {f.depart_month}  "
                     f"{money(cur, f.price):>11}  ({f.depart_date:%d %b}, {f.stay_days} days)")
    if not best:
        lines.append("  (no fares found today)")
    lines += ["", f"Google Flights checks used this month: {serp_month} of {serp_cap} (free plan).",
              "No action needed — this is your weekly sign that the tracker is running."]
    return f"📊 Weekly Japan flight summary — {today:%d %b}", "\n".join(lines)


def format_warning(problem: str) -> tuple[str, str]:
    return ("⚠️ Flight tracker problem: " + problem,
            "The daily flight tracker hit a problem:\n\n  " + problem +
            "\n\nCheck the Actions tab of your GitHub repository for the log. "
            "Common causes: an expired API token or the provider being down.")


def send_email(subject: str, body: str, env: dict) -> None:
    user, pwd = env.get("SMTP_USER"), env.get("SMTP_PASSWORD")
    if not user or not pwd:
        raise RuntimeError("SMTP_USER and SMTP_PASSWORD must be set to send email")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, user, env.get("ALERT_TO") or user
    msg.set_content(body)
    host, port = env.get("SMTP_HOST") or "smtp.gmail.com", int(env.get("SMTP_PORT") or 465)
    with smtplib.SMTP_SSL(host, port, timeout=60) as s:
        s.login(user, pwd)
        s.send_message(msg)
