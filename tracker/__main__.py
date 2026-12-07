"""Command line:

  python -m tracker run [--dry-run]   daily job (dry run prints messages instead of sending)
  python -m tracker check             test your setup: Aviasales token + Telegram (sends a test message)
  python -m tracker check --google    also spend 1 free Google Flights search to test SerpApi
"""
from __future__ import annotations

import argparse
import logging
import os
import sys
from datetime import date

from .config import load_config
from .http import http_get
from .main import run
from .notify import format_warning, send_message
from .serpapi import confirm
from .travelpayouts import fetch_fares


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tracker")
    ap.add_argument("command", choices=["run", "check"])
    ap.add_argument("--config", default="config.toml")
    ap.add_argument("--db", default="data/prices.db")
    ap.add_argument("--dry-run", action="store_true", help="print messages instead of sending")
    ap.add_argument("--google", action="store_true", help="check: also test SerpApi (1 search)")
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cfg, env = load_config(args.config), dict(os.environ)

    def send(subject: str, body: str) -> None:
        if args.dry_run:
            print(f"\n===== EMAIL: {subject}\n{body}\n")
        else:
            send_message(subject, body, env)

    if args.command == "check":
        return check(cfg, env, send, args.google)

    try:
        s = run(cfg, args.db, date.today(), env, http_get, send)
    except Exception as e:
        logging.exception("run failed")
        try:
            send(*format_warning(f"the daily run crashed: {e}"))
        except Exception:
            logging.exception("could not send the warning email either")
        return 1
    print(f"fares={s.fares} candidates={s.candidates} google_checks={s.serp_searches} "
          f"deals={s.alerts_sent} emails={s.emails}")
    return 0


def check(cfg, env, send, google: bool) -> int:
    ok = True
    token = env.get("TRAVELPAYOUTS_TOKEN")
    if not token:
        print("✗ TRAVELPAYOUTS_TOKEN is missing"); ok = False
    else:
        o, c, m = cfg.origins[0], cfg.destinations[0], cfg.depart_months()[0]
        payload = http_get("https://api.travelpayouts.com/aviasales/v3/prices_for_dates",
                           {"origin": o, "destination": c, "departure_at": m, "return_at": m,
                            "one_way": "false", "currency": cfg.currency.lower(),
                            "limit": 5, "token": token})
        fares = fetch_fares(o, c, m, m, token, cfg.currency, lambda u, p: payload)
        if payload.get("success"):
            print(f"✓ Aviasales works: {len(fares)} sample fares for {o}-{c} {m}")
            for f in fares[:3]:
                print(f"    {f.trip_key} {cfg.currency} {f.price}")
        else:
            print(f"✗ Aviasales error: {payload.get('error') or payload}"); ok = False
    key = env.get("SERPAPI_KEY")
    if not key:
        print("! SERPAPI_KEY is missing — deals will be sent unconfirmed")
    elif google and ok and fares:
        lc = confirm(fares[0], cfg, key, http_get)
        print(f"{'✓' if lc.live_price else '✗'} Google Flights: live price {lc.live_price}, "
              f"level {lc.price_level}, typical {lc.typical_range} — {lc.note}")
    try:
        send("✅ Flight tracker test message", "Your flight tracker can reach you. All set!")
        print("✓ Test message sent (check Telegram)")
    except Exception as e:
        print(f"✗ Sending the test message failed: {e}"); ok = False
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
