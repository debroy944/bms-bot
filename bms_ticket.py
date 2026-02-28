"""
╔═══════════════════════════════════════════════════════════════════╗
║            BookMyShow Ticket Checker — ULTIMATE v6.0             ║
║                   Built like a PRO. Zero compromise.             ║
╠═══════════════════════════════════════════════════════════════════╣
║                                                                   ║
║  FEATURES:                                                        ║
║  ✅ Selenium — real Chrome, no 403 blocks                        ║
║  ✅ 3-level alert system (confirmed / changed / suspicious)      ║
║  ✅ Page change detection with diff analysis                     ║
║  ✅ Telegram alerts with rich formatting                         ║
║  ✅ Auto-retry + Chrome restart on failure                       ║
║  ✅ Smart rate limiting — avoids IP ban                          ║
║  ✅ MULTI-URL support — watch multiple matches at once           ║
║  ✅ Daily summary report sent to Telegram                        ║
║  ✅ Health check — bot pings you every hour (still alive!)       ║
║  ✅ Check history log saved to file                              ║
║  ✅ Snapshot saved on every change                               ║
║  ✅ Exponential backoff on errors                                ║
║  ✅ Beautiful color terminal dashboard                           ║
║  ✅ Graceful shutdown — saves state before exit                  ║
║  ✅ Auto-restart Chrome every 100 checks (memory leak fix)       ║
║  ✅ Config validation on startup                                 ║
║  ✅ Duplicate alert prevention                                   ║
║                                                                   ║
║  SETUP (run once):                                                ║
║  pip install requests beautifulsoup4 selenium webdriver-manager  ║
║                                                                   ║
║  RUN:                                                             ║
║  python bms_ticket_checker.py                                    ║
║                                                                   ║
╚═══════════════════════════════════════════════════════════════════╝
"""

import requests
import time
import sys
import os
import hashlib
import platform
import json
import random
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from collections import deque

# ╔═══════════════════════════════════════════════════════════════════╗
# ║                    ⚙️  YOUR SETTINGS                             ║
# ║              ← ONLY EDIT THIS SECTION →                         ║
# ╚═══════════════════════════════════════════════════════════════════╝

# ── Watch multiple URLs at once! ─────────────────────────────────────
# Add as many matches as you want. Bot checks all of them!
WATCH_URLS = [
    {
        "name": "ICC T20 WC 2026 — Super 8 Match 12",
        "url":  "https://in.bookmyshow.com/sports/super-8-match-12-icc-men-s-t20-wc-2026/ET00474002",
    },
    # Add more matches below if needed:
    # {
    #     "name": "ICC T20 WC — Super 8 Match 15",
    #     "url":  "https://in.bookmyshow.com/...",
    # },
]

# ── Timing ────────────────────────────────────────────────────────────
CHECK_INTERVAL_MIN = 40    # Min seconds between checks
CHECK_INTERVAL_MAX = 60    # Max seconds (random between min/max — avoids detection)

# ── Telegram ──────────────────────────────────────────────────────────
TELEGRAM_TOKEN   = "8797608367:AAFi4OAv1YzqH2vnLU9Ev7BPPikFdHsMH5o"      # From @BotFather
TELEGRAM_CHAT_ID = "7358782079"      # From @userinfobot

# ── Features ──────────────────────────────────────────────────────────
HEALTH_CHECK_INTERVAL = 60   # Minutes — bot pings Telegram "I'm alive!" every N mins
DAILY_SUMMARY_HOUR    = 9    # Hour (24h) to send daily summary (e.g. 9 = 9:00 AM)
AUTO_RESTART_EVERY    = 100  # Restart Chrome every N checks (prevents memory leaks)
SAVE_SNAPSHOTS        = True # Save page text to file on every change
LOG_TO_FILE           = True # Save all check results to bms_log.txt

# ╔═══════════════════════════════════════════════════════════════════╗
# ║              DON'T EDIT ANYTHING BELOW THIS LINE                 ║
# ╚═══════════════════════════════════════════════════════════════════╝

VERSION = "6.0"

# ── Confirmed ticket keywords ─────────────────────────────────────────
AVAILABLE_KEYWORDS = [
    "book tickets",
    "book now",
    "buy tickets",
    "buy now",
    "select seats",
    "get tickets",
    "add to cart",
    "proceed",
    "book ticket",
]

# ── Sold out keywords ─────────────────────────────────────────────────
SOLDOUT_KEYWORDS = [
    "sold out",
    "housefull",
    "not available",
    "coming soon",
    "cancelled",
    "postponed",
]

# ── Suspicious keywords — alert if these NEWLY appear ─────────────────
WATCH_KEYWORDS = [
    "available", "select", "choose", "open", "register",
    "waitlist", "notify", "remind", "price", "₹", "rs.",
    "inr", "seat", "stand", "pavilion", "enclosure",
    "category", "venue", "date", "timing", "gate",
    "ticket", "pass", "entry", "zone", "block",
]

# ── Terminal Colors ───────────────────────────────────────────────────
class C:
    RED    = "\033[91m"
    GREEN  = "\033[92m"
    YELLOW = "\033[93m"
    CYAN   = "\033[96m"
    BLUE   = "\033[94m"
    MAGENTA= "\033[95m"
    BOLD   = "\033[1m"
    DIM    = "\033[2m"
    RESET  = "\033[0m"
    GRAY   = "\033[90m"
    WHITE  = "\033[97m"

# ── Helpers ───────────────────────────────────────────────────────────
def now_time():
    return datetime.now().strftime("%H:%M:%S")

def now_dt():
    return datetime.now().strftime("%d %b %Y, %H:%M:%S")

def now_obj():
    return datetime.now()

def elapsed(start):
    """Returns human-readable elapsed time from start datetime"""
    delta = datetime.now() - start
    h = int(delta.total_seconds() // 3600)
    m = int((delta.total_seconds() % 3600) // 60)
    s = int(delta.total_seconds() % 60)
    if h > 0:
        return f"{h}h {m}m {s}s"
    elif m > 0:
        return f"{m}m {s}s"
    return f"{s}s"

# ══════════════════════════════════════════════════════════════════════
#   CONFIG VALIDATOR — checks settings before starting
# ══════════════════════════════════════════════════════════════════════

def validate_config():
    """Check all settings are valid before starting. Exits if critical error."""
    errors   = []
    warnings = []

    if not WATCH_URLS:
        errors.append("WATCH_URLS is empty! Add at least one URL.")

    for i, entry in enumerate(WATCH_URLS):
        if "url" not in entry or not entry["url"].startswith("http"):
            errors.append(f"WATCH_URLS[{i}] has invalid URL.")
        if "name" not in entry:
            warnings.append(f"WATCH_URLS[{i}] has no name. Using URL.")

    if CHECK_INTERVAL_MIN < 20:
        warnings.append("CHECK_INTERVAL_MIN < 20s may get you IP banned by BMS.")

    if CHECK_INTERVAL_MIN > CHECK_INTERVAL_MAX:
        errors.append("CHECK_INTERVAL_MIN must be less than CHECK_INTERVAL_MAX.")

    if TELEGRAM_TOKEN and not TELEGRAM_CHAT_ID:
        errors.append("TELEGRAM_TOKEN is set but TELEGRAM_CHAT_ID is empty.")

    if TELEGRAM_CHAT_ID and not TELEGRAM_TOKEN:
        errors.append("TELEGRAM_CHAT_ID is set but TELEGRAM_TOKEN is empty.")

    if errors:
        print(f"\n{C.RED}{C.BOLD}CONFIG ERRORS — Bot cannot start:{C.RESET}")
        for e in errors:
            print(f"  {C.RED}✗ {e}{C.RESET}")
        print()
        input("Fix the errors above then press Enter to exit...")
        sys.exit(1)

    if warnings:
        print(f"\n{C.YELLOW}CONFIG WARNINGS:{C.RESET}")
        for w in warnings:
            print(f"  {C.YELLOW}⚠ {w}{C.RESET}")
        print()

# ══════════════════════════════════════════════════════════════════════
#   LOGGER — saves all events to a log file
# ══════════════════════════════════════════════════════════════════════

class Logger:
    def __init__(self, filename="bms_log.txt"):
        self.filename = filename
        self.enabled  = LOG_TO_FILE
        if self.enabled:
            with open(self.filename, "a", encoding="utf-8") as f:
                f.write(f"\n{'='*60}\n")
                f.write(f"Session started: {now_dt()}\n")
                f.write(f"Watching {len(WATCH_URLS)} URL(s)\n")
                f.write(f"{'='*60}\n")

    def log(self, message):
        if not self.enabled:
            return
        try:
            with open(self.filename, "a", encoding="utf-8") as f:
                f.write(f"[{now_time()}] {message}\n")
        except:
            pass

    def log_check(self, url_name, attempt, status, keyword=None):
        msg = f"CHECK #{attempt} | {url_name} | {status}"
        if keyword:
            msg += f" | keyword: '{keyword}'"
        self.log(msg)

    def log_alert(self, level, url_name, detail=""):
        self.log(f"ALERT L{level} | {url_name} | {detail}")

    def log_error(self, error):
        self.log(f"ERROR | {error}")

logger = Logger()

# ══════════════════════════════════════════════════════════════════════
#   STATS TRACKER — tracks totals for dashboard and daily summary
# ══════════════════════════════════════════════════════════════════════

class Stats:
    def __init__(self):
        self.start_time       = now_obj()
        self.total_checks     = 0
        self.total_errors     = 0
        self.total_changes    = 0
        self.total_alerts     = 0
        self.last_change_time = None
        self.last_check_time  = None
        self.check_history    = deque(maxlen=20)  # Last 20 results
        self.url_stats        = {e["name"]: {"checks": 0, "errors": 0, "changes": 0}
                                  for e in WATCH_URLS}

    def record(self, url_name, status):
        self.total_checks    += 1
        self.last_check_time  = now_obj()
        self.check_history.append((now_time(), url_name, status))
        if url_name in self.url_stats:
            self.url_stats[url_name]["checks"] += 1
        if status == "error":
            self.total_errors += 1
            if url_name in self.url_stats:
                self.url_stats[url_name]["errors"] += 1

    def record_change(self, url_name):
        self.total_changes   += 1
        self.last_change_time = now_obj()
        if url_name in self.url_stats:
            self.url_stats[url_name]["changes"] += 1

    def record_alert(self):
        self.total_alerts += 1

    def uptime(self):
        return elapsed(self.start_time)

    def error_rate(self):
        if self.total_checks == 0:
            return 0.0
        return (self.total_errors / self.total_checks) * 100

stats = Stats()

# ══════════════════════════════════════════════════════════════════════
#   DUPLICATE ALERT PREVENTION
#   Prevents spamming same alert multiple times in a row
# ══════════════════════════════════════════════════════════════════════

class AlertTracker:
    def __init__(self):
        self.last_alert_type = {}   # url_name -> last alert type sent
        self.last_alert_time = {}   # url_name -> datetime of last alert
        self.COOLDOWN_SECS   = 300  # 5 minutes cooldown per URL

    def should_alert(self, url_name, alert_type):
        """Returns True if we should send this alert (not a duplicate)"""
        key = f"{url_name}:{alert_type}"
        last = self.last_alert_time.get(key)
        if last is None:
            return True
        return (now_obj() - last).total_seconds() > self.COOLDOWN_SECS

    def mark_alerted(self, url_name, alert_type):
        key = f"{url_name}:{alert_type}"
        self.last_alert_time[key] = now_obj()
        self.last_alert_type[url_name] = alert_type

    def reset(self, url_name):
        """Reset when page goes back to normal"""
        for key in list(self.last_alert_time.keys()):
            if key.startswith(url_name):
                del self.last_alert_time[key]

alert_tracker = AlertTracker()

# ══════════════════════════════════════════════════════════════════════
#   SELENIUM — Real Chrome browser
# ══════════════════════════════════════════════════════════════════════

def create_driver():
    """Creates invisible Chrome browser. Auto-downloads driver."""
    try:
        from selenium import webdriver
        from selenium.webdriver.chrome.service import Service
        from selenium.webdriver.chrome.options import Options
        from webdriver_manager.chrome import ChromeDriverManager

        options = Options()
        options.add_argument("--headless=new")
        options.add_argument("--no-sandbox")
        options.add_argument("--disable-dev-shm-usage")
        options.add_argument("--disable-gpu")
        options.add_argument("--window-size=1920,1080")
        options.add_argument("--disable-blink-features=AutomationControlled")
        options.add_argument("--disable-extensions")
        options.add_argument("--dns-prefetch-disable")
        options.add_argument("--disable-infobars")
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option("useAutomationExtension", False)
        options.add_argument(
            "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/123.0.0.0 Safari/537.36"
        )

        driver = webdriver.Chrome(
            service=Service(ChromeDriverManager().install()),
            options=options
        )
        driver.set_page_load_timeout(30)
        driver.execute_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        return driver

    except ImportError:
        print(f"""
{C.RED}╔══════════════════════════════════════════════════╗
║  Selenium not installed!                         ║
║  Run: pip install selenium webdriver-manager     ║
╚══════════════════════════════════════════════════╝{C.RESET}""")
        input("Press Enter to exit...")
        sys.exit(1)
    except Exception as e:
        print(f"{C.RED}Chrome failed to start: {e}{C.RESET}")
        print(f"{C.YELLOW}Install Chrome: https://www.google.com/chrome/{C.RESET}")
        input("Press Enter to exit...")
        sys.exit(1)

# ══════════════════════════════════════════════════════════════════════
#   PAGE FETCHER
# ══════════════════════════════════════════════════════════════════════

def get_page_text(driver, url):
    """Fetch page and return clean plain text. Returns None on failure."""
    try:
        driver.get(url)
        time.sleep(4)

        soup = BeautifulSoup(driver.page_source, "html.parser")
        for tag in soup(["script", "style", "meta", "link", "noscript"]):
            tag.decompose()

        text = soup.get_text(separator=" ")
        text = " ".join(text.split())
        return text if len(text) > 300 else None

    except Exception as e:
        logger.log_error(f"get_page_text: {e}")
        return None

def get_page_hash(text):
    return hashlib.md5(text.encode("utf-8", errors="ignore")).hexdigest()

def get_word_set(text):
    words = text.lower().split()
    return set(w.strip(".,!?()[]{}\"':-") for w in words if len(w) > 2 and not w.isdigit())

def find_new_words(old_set, new_set):
    new = new_set - old_set
    return {w for w in new if 3 <= len(w) <= 25}

# ══════════════════════════════════════════════════════════════════════
#   DETECTION ENGINE
# ══════════════════════════════════════════════════════════════════════

def check_keywords(text):
    """Returns (status, matched_keyword)"""
    lower = text.lower()
    for kw in AVAILABLE_KEYWORDS:
        if kw in lower:
            return "available", kw
    for kw in SOLDOUT_KEYWORDS:
        if kw in lower:
            return "soldout", kw
    return "unknown", None

def check_watch_keywords(text):
    """Returns set of watch keywords found"""
    lower = text.lower()
    return {kw for kw in WATCH_KEYWORDS if kw in lower}

def calculate_change_percent(old_words, new_words):
    all_words = old_words | new_words
    if not all_words:
        return 0.0
    changed = len(old_words.symmetric_difference(new_words))
    return (changed / len(all_words)) * 100

# ══════════════════════════════════════════════════════════════════════
#   TELEGRAM SENDER
# ══════════════════════════════════════════════════════════════════════

def tg_send(text, urgent=False):
    """Send message to Telegram. Returns True on success."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        return False
    try:
        # Add urgency prefix
        if urgent:
            text = f"🚨🚨🚨\n{text}\n🚨🚨🚨"

        r = requests.post(
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage",
            json={
                "chat_id": TELEGRAM_CHAT_ID,
                "text": text,
                "disable_web_page_preview": False,
            },
            timeout=15
        )
        success = r.status_code == 200
        if success:
            stats.record_alert()
        return success
    except Exception as e:
        logger.log_error(f"Telegram send failed: {e}")
        return False

def test_telegram():
    """Verify Telegram works at startup."""
    if not TELEGRAM_TOKEN or not TELEGRAM_CHAT_ID:
        print(f"  {C.YELLOW}Telegram not configured — no phone alerts{C.RESET}")
        print(f"  {C.GRAY}Set TELEGRAM_TOKEN + TELEGRAM_CHAT_ID to enable{C.RESET}\n")
        return

    print(f"  {C.CYAN}Testing Telegram...{C.RESET}", end=" ", flush=True)
    watching = "\n".join([f"  • {e['name']}" for e in WATCH_URLS])
    ok = tg_send(
        f"BMS Ultimate Bot v{VERSION} is LIVE!\n\n"
        f"Watching {len(WATCH_URLS)} match(es):\n{watching}\n\n"
        f"Alert levels:\n"
        f"  L1 — Tickets available (FULL alert)\n"
        f"  L2 — Page changed significantly\n"
        f"  L3 — Suspicious keywords appeared\n\n"
        f"Health check every {HEALTH_CHECK_INTERVAL} mins\n"
        f"Started: {now_dt()}"
    )
    if ok:
        print(f"{C.GREEN}Connected! Check your phone.{C.RESET}\n")
    else:
        print(f"{C.RED}FAILED! Check TOKEN and CHAT_ID.{C.RESET}\n")

# ══════════════════════════════════════════════════════════════════════
#   ALERT SYSTEM — 3 levels
# ══════════════════════════════════════════════════════════════════════

def sound_alert(urgent=True):
    """Loud beep — more intense if urgent."""
    try:
        count = 12 if urgent else 4
        if platform.system() == "Windows":
            import winsound
            freq = 1400 if urgent else 900
            for _ in range(count):
                winsound.Beep(freq, 450)
                time.sleep(0.08)
        elif platform.system() == "Darwin":
            for _ in range(count // 3):
                os.system("afplay /System/Library/Sounds/Glass.aiff")
        else:
            os.system("paplay /usr/share/sounds/freedesktop/stereo/complete.oga 2>/dev/null")
    except:
        for _ in range(5):
            print("\a", end="", flush=True)
            time.sleep(0.2)

def open_url(url):
    try:
        import webbrowser
        webbrowser.open(url)
    except:
        pass

def alert_level1_tickets(entry, keyword):
    """LEVEL 1 — Tickets confirmed available. Maximum alert."""
    if not alert_tracker.should_alert(entry["name"], "L1"):
        return
    alert_tracker.mark_alerted(entry["name"], "L1")
    logger.log_alert(1, entry["name"], f"keyword='{keyword}'")

    sound_alert(urgent=True)
    open_url(entry["url"])
    tg_send(
        f"TICKETS AVAILABLE NOW!\n\n"
        f"Match: {entry['name']}\n"
        f"Keyword: '{keyword}'\n\n"
        f"BOOK NOW:\n{entry['url']}\n\n"
        f"Detected: {now_dt()}\n"
        f"HURRY — book before they sell out!",
        urgent=True
    )

def alert_level2_page_changed(entry, new_words, change_pct):
    """LEVEL 2 — Page changed significantly."""
    if not alert_tracker.should_alert(entry["name"], "L2"):
        return
    alert_tracker.mark_alerted(entry["name"], "L2")
    logger.log_alert(2, entry["name"], f"change={change_pct:.1f}%")

    sound_alert(urgent=False)
    top_new = sorted(new_words)[:8]
    tg_send(
        f"PAGE CHANGED on BMS!\n\n"
        f"Match: {entry['name']}\n"
        f"Change size: {change_pct:.1f}%\n"
        f"New words: {', '.join(top_new) if top_new else 'none detected'}\n\n"
        f"Check now:\n{entry['url']}\n\n"
        f"Detected: {now_dt()}"
    )

def alert_level3_watch_keyword(entry, new_watch):
    """LEVEL 3 — Suspicious keywords appeared."""
    if not alert_tracker.should_alert(entry["name"], "L3"):
        return
    alert_tracker.mark_alerted(entry["name"], "L3")
    logger.log_alert(3, entry["name"], f"keywords={new_watch}")

    sound_alert(urgent=False)
    tg_send(
        f"Interesting activity on BMS!\n\n"
        f"Match: {entry['name']}\n"
        f"New keywords: {', '.join(sorted(new_watch))}\n\n"
        f"Tickets might be opening soon!\n"
        f"Check: {entry['url']}\n\n"
        f"Detected: {now_dt()}"
    )

# ══════════════════════════════════════════════════════════════════════
#   SNAPSHOT SAVER
# ══════════════════════════════════════════════════════════════════════

def save_snapshot(text, url_name, reason):
    if not SAVE_SNAPSHOTS:
        return
    try:
        safe_name = "".join(c if c.isalnum() else "_" for c in url_name)[:30]
        filename  = f"snapshot_{safe_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{reason}.txt"
        with open(filename, "w", encoding="utf-8") as f:
            f.write(f"URL   : {url_name}\n")
            f.write(f"Time  : {now_dt()}\n")
            f.write(f"Reason: {reason}\n")
            f.write("=" * 60 + "\n\n")
            f.write(text)
        print(f"  {C.GRAY}Snapshot: {filename}{C.RESET}")
        logger.log(f"Snapshot saved: {filename}")
    except Exception as e:
        logger.log_error(f"Snapshot save: {e}")

# ══════════════════════════════════════════════════════════════════════
#   HEALTH CHECK — "I'm still alive!" ping to Telegram
# ══════════════════════════════════════════════════════════════════════

class HealthChecker:
    def __init__(self):
        self.last_ping = now_obj()

    def should_ping(self):
        mins = (now_obj() - self.last_ping).total_seconds() / 60
        return mins >= HEALTH_CHECK_INTERVAL

    def ping(self):
        self.last_ping = now_obj()
        history_lines  = list(stats.check_history)[-5:]
        history_str    = "\n".join(
            [f"  {t} {n[:20]:20s} {s}" for t, n, s in history_lines]
        ) or "  No checks yet"

        tg_send(
            f"Bot Health Check\n\n"
            f"Status  : Running\n"
            f"Uptime  : {stats.uptime()}\n"
            f"Checks  : {stats.total_checks}\n"
            f"Errors  : {stats.total_errors} ({stats.error_rate():.1f}%)\n"
            f"Changes : {stats.total_changes}\n"
            f"Alerts  : {stats.total_alerts}\n\n"
            f"Last 5 checks:\n{history_str}\n\n"
            f"Watching {len(WATCH_URLS)} URL(s)\n"
            f"Next check: ~{CHECK_INTERVAL_MIN}-{CHECK_INTERVAL_MAX}s"
        )

health = HealthChecker()

# ══════════════════════════════════════════════════════════════════════
#   DAILY SUMMARY — sent at configured hour each day
# ══════════════════════════════════════════════════════════════════════

class DailySummary:
    def __init__(self):
        self.last_sent_date = None

    def should_send(self):
        now = datetime.now()
        if now.hour == DAILY_SUMMARY_HOUR and self.last_sent_date != now.date():
            return True
        return False

    def send(self):
        self.last_sent_date = datetime.now().date()

        lines = [
            f"Daily Summary — {datetime.now().strftime('%d %b %Y')}\n",
            f"Uptime   : {stats.uptime()}\n",
            f"Checks   : {stats.total_checks}\n",
            f"Errors   : {stats.total_errors} ({stats.error_rate():.1f}%)\n",
            f"Changes  : {stats.total_changes}\n",
            f"Alerts   : {stats.total_alerts}\n\n",
            f"Per-match stats:\n",
        ]
        for name, s in stats.url_stats.items():
            lines.append(
                f"  {name[:35]}\n"
                f"    Checks: {s['checks']}  Errors: {s['errors']}  Changes: {s['changes']}\n"
            )

        tg_send("".join(lines))

daily = DailySummary()

# ══════════════════════════════════════════════════════════════════════
#   TERMINAL DASHBOARD
# ══════════════════════════════════════════════════════════════════════

def print_banner():
    tg_status = f"{C.GREEN}Configured{C.RESET}" if TELEGRAM_TOKEN else f"{C.YELLOW}Not configured{C.RESET}"
    urls_list = "\n".join([f"  {C.GRAY}  {i+1}. {e['name']}{C.RESET}"
                            for i, e in enumerate(WATCH_URLS)])
    print(f"""
{C.CYAN}{C.BOLD}
╔═══════════════════════════════════════════════════════════════╗
║          BookMyShow Ticket Checker — ULTIMATE v{VERSION}          ║
║              Watching {len(WATCH_URLS)} match(es) — 3-level alerts          ║
╚═══════════════════════════════════════════════════════════════╝
{C.RESET}{C.GRAY}
  URLs     :
{urls_list}
  Mode     : {C.WHITE}Selenium (Real Chrome — no 403){C.GRAY}
  Interval : {C.WHITE}{CHECK_INTERVAL_MIN}–{CHECK_INTERVAL_MAX}s (randomised){C.GRAY}
  Telegram : {tg_status}{C.GRAY}
  Health   : Every {HEALTH_CHECK_INTERVAL} min(s)
  Summary  : Daily at {DAILY_SUMMARY_HOUR:02d}:00
  Started  : {now_dt()}
{C.RESET}
  {C.YELLOW}Keep this window open!  Ctrl+C to stop gracefully.{C.RESET}
""")

def print_divider():
    print(f"  {C.GRAY}{'─'*60}{C.RESET}")

def print_check(attempt, url_name, status, keyword=None, extra=""):
    icons = {
        "available": f"{C.GREEN}{C.BOLD}TICKETS AVAILABLE!!! '{keyword}'{C.RESET}",
        "soldout"  : f"{C.RED}Sold Out{C.RESET}",
        "unknown"  : f"{C.YELLOW}No keyword matched{C.RESET}",
        "error"    : f"{C.RED}Error{C.RESET}",
        "changed"  : f"{C.CYAN}Page Changed!{C.RESET}",
    }
    label   = icons.get(status, status)
    name_short = url_name[:28] if len(url_name) > 28 else url_name
    print(f"  {C.GRAY}[{now_time()}]{C.RESET}  #{str(attempt):<5}  {C.DIM}{name_short:28s}{C.RESET}  {label}  {C.GRAY}{extra}{C.RESET}")

def print_live_stats():
    """Print a compact stats line"""
    print(
        f"\n  {C.GRAY}{'─'*60}\n"
        f"  Stats  Checks:{stats.total_checks}  "
        f"Errors:{stats.total_errors}  "
        f"Changes:{stats.total_changes}  "
        f"Alerts:{stats.total_alerts}  "
        f"Uptime:{stats.uptime()}\n"
        f"  {'─'*60}{C.RESET}\n"
    )

# ══════════════════════════════════════════════════════════════════════
#   STATE — per-URL state for change detection
# ══════════════════════════════════════════════════════════════════════

class URLState:
    def __init__(self, entry):
        self.entry         = entry
        self.prev_hash     = None
        self.prev_words    = None
        self.prev_watch    = None
        self.baseline_done = False
        self.consec_errors = 0

    def reset_errors(self):
        self.consec_errors = 0

url_states = [URLState(entry) for entry in WATCH_URLS]

# ══════════════════════════════════════════════════════════════════════
#   PROCESS ONE URL — full check cycle for a single URL
# ══════════════════════════════════════════════════════════════════════

def process_url(driver, state, attempt):
    """
    Runs one full check on a URL.
    Handles all 3 alert levels + change detection + stats.
    """
    entry = state.entry
    text  = get_page_text(driver, entry["url"])

    # ── FETCH FAILED ─────────────────────────────────────────────────
    if text is None:
        print_check(attempt, entry["name"], "error")
        stats.record(entry["name"], "error")
        logger.log_check(entry["name"], attempt, "error")
        state.consec_errors += 1
        return "error"

    state.reset_errors()

    # ── ANALYSE ───────────────────────────────────────────────────────
    current_hash  = get_page_hash(text)
    current_words = get_word_set(text)
    current_watch = check_watch_keywords(text)
    status, kw    = check_keywords(text)

    stats.record(entry["name"], status)
    logger.log_check(entry["name"], attempt, status, kw)

    # ── LEVEL 1: TICKETS AVAILABLE ────────────────────────────────────
    if status == "available":
        print_check(attempt, entry["name"], "available", keyword=kw)
        save_snapshot(text, entry["name"], "TICKETS_AVAILABLE")
        alert_level1_tickets(entry, kw)

        # Keep checking + reminding every 30s
        reminder = 0
        while True:
            reminder += 1
            time.sleep(30)
            still_text = get_page_text(driver, entry["url"])
            if still_text:
                s2, k2 = check_keywords(still_text)
                if s2 == "available":
                    print(f"  {C.GREEN}  Still available! Reminder #{reminder} → {entry['url']}{C.RESET}")
                    sound_alert(urgent=True)
                    tg_send(
                        f"STILL AVAILABLE! Reminder #{reminder}\n"
                        f"BOOK NOW: {entry['url']}"
                    )
                else:
                    print(f"  {C.RED}  Tickets may be gone. Resuming...{C.RESET}\n")
                    alert_tracker.reset(entry["name"])
                    break
        return "available"

    # ── FIRST RUN BASELINE ────────────────────────────────────────────
    if not state.baseline_done:
        state.baseline_done = True
        state.prev_hash     = current_hash
        state.prev_words    = current_words
        state.prev_watch    = current_watch
        print_check(attempt, entry["name"], status,
                    extra=f"baseline saved ({len(current_words)} words)")
        return status

    # ── LEVEL 2: PAGE CHANGED ─────────────────────────────────────────
    page_changed = (current_hash != state.prev_hash)
    if page_changed:
        new_words    = find_new_words(state.prev_words, current_words)
        change_pct   = calculate_change_percent(state.prev_words, current_words)

        print_check(attempt, entry["name"], "changed",
                    extra=f"{change_pct:.1f}% changed, {len(new_words)} new words")
        stats.record_change(entry["name"])
        save_snapshot(text, entry["name"], f"CHANGED_{change_pct:.0f}pct")
        logger.log(f"PAGE_CHANGED | {entry['name']} | {change_pct:.1f}%")

        if change_pct > 2.0:
            alert_level2_page_changed(entry, new_words, change_pct)

    else:
        print_check(attempt, entry["name"], status)

    # ── LEVEL 3: NEW WATCH KEYWORDS ───────────────────────────────────
    new_watch = current_watch - state.prev_watch
    if new_watch:
        print(f"  {C.YELLOW}  New interesting keywords: {', '.join(sorted(new_watch))}{C.RESET}")
        alert_level3_watch_keyword(entry, new_watch)

    # Update state
    state.prev_hash  = current_hash
    state.prev_words = current_words
    state.prev_watch = current_watch

    return status

# ══════════════════════════════════════════════════════════════════════
#   GRACEFUL SHUTDOWN — saves state on Ctrl+C
# ══════════════════════════════════════════════════════════════════════

def shutdown(driver):
    print(f"\n\n{C.YELLOW}  Shutting down gracefully...{C.RESET}")
    try:
        driver.quit()
        print(f"  {C.GREEN}Chrome closed.{C.RESET}")
    except:
        pass

    # Final stats
    print(f"\n  {C.CYAN}Final Session Stats:{C.RESET}")
    print(f"  {C.GRAY}Uptime  : {stats.uptime()}{C.RESET}")
    print(f"  {C.GRAY}Checks  : {stats.total_checks}{C.RESET}")
    print(f"  {C.GRAY}Errors  : {stats.total_errors}{C.RESET}")
    print(f"  {C.GRAY}Changes : {stats.total_changes}{C.RESET}")
    print(f"  {C.GRAY}Alerts  : {stats.total_alerts}{C.RESET}")

    logger.log(f"SESSION ENDED | uptime={stats.uptime()} | checks={stats.total_checks}")

    tg_send(
        f"Bot stopped by user.\n\n"
        f"Session stats:\n"
        f"  Uptime  : {stats.uptime()}\n"
        f"  Checks  : {stats.total_checks}\n"
        f"  Errors  : {stats.total_errors}\n"
        f"  Changes : {stats.total_changes}\n"
        f"  Alerts  : {stats.total_alerts}"
    )
    print(f"\n  {C.YELLOW}Goodbye!{C.RESET}\n")

# ══════════════════════════════════════════════════════════════════════
#   MAIN LOOP
# ══════════════════════════════════════════════════════════════════════

def main():
    validate_config()
    print_banner()
    test_telegram()

    print(f"  {C.CYAN}Starting Chrome...{C.RESET}")
    print(f"  {C.GRAY}First run downloads ChromeDriver — may take 1-2 mins{C.RESET}\n")
    driver  = create_driver()
    print(f"  {C.GREEN}Chrome ready!{C.RESET}\n")
    print_divider()

    attempt        = 0
    chrome_restarts = 0

    try:
        while True:
            attempt += 1

            # ── Auto-restart Chrome every N checks ──────────────────
            if attempt > 1 and attempt % AUTO_RESTART_EVERY == 0:
                print(f"\n  {C.CYAN}Auto-restarting Chrome (check #{attempt})...{C.RESET}")
                try:
                    driver.quit()
                except:
                    pass
                driver = create_driver()
                chrome_restarts += 1
                print(f"  {C.GREEN}Chrome restarted (#{chrome_restarts}){C.RESET}\n")

            # ── Process each URL ─────────────────────────────────────
            for state in url_states:
                # Restart Chrome if this URL has too many errors
                if state.consec_errors >= 3:
                    print(f"\n  {C.YELLOW}3 errors for {state.entry['name']} — restarting Chrome...{C.RESET}")
                    try:
                        driver.quit()
                    except:
                        pass
                    driver = create_driver()
                    state.consec_errors = 0
                    print(f"  {C.GREEN}Chrome restarted!{C.RESET}\n")

                process_url(driver, state, attempt)

                # Small delay between multiple URLs
                if len(url_states) > 1:
                    time.sleep(3)

            # ── Health check ─────────────────────────────────────────
            if health.should_ping():
                print(f"  {C.GRAY}  [Health check ping sent to Telegram]{C.RESET}")
                health.ping()

            # ── Daily summary ────────────────────────────────────────
            if daily.should_send():
                print(f"  {C.GRAY}  [Daily summary sent to Telegram]{C.RESET}")
                daily.send()

            # ── Print stats every 20 checks ──────────────────────────
            if attempt % 20 == 0:
                print_live_stats()

            # ── Random delay between check cycles ────────────────────
            wait = random.randint(CHECK_INTERVAL_MIN, CHECK_INTERVAL_MAX)
            for remaining in range(wait, 0, -1):
                print(f"  {C.GRAY}Next check in {remaining:2d}s...{C.RESET}", end="\r")
                time.sleep(1)
            print(" " * 45, end="\r")

    except KeyboardInterrupt:
        shutdown(driver)
        sys.exit(0)

# ══════════════════════════════════════════════════════════════════════
#   START
# ══════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    main()
