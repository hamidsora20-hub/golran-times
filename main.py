
import os
import re
import json
import time
import html
import hashlib
import urllib.request
import urllib.parse
import urllib.error
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

# =====================================
# تنظیمات اصلی گلران تایمز
# =====================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL = "@GolranTimes"

MAX_NEWS_PER_RUN = 5
STATE_FILE = "published.json"

BASE_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

# =====================================
# موضوعات خبری
# =====================================

CATEGORIES = {
    "🇦🇫 افغانستان": "اخبار افغانستان",
    "🌍 جهان": "اخبار مهم جهان",
    "⚽ ورزش": "اخبار ورزشی فوتبال و ورزش",
    "💻 تکنولوژی": "اخبار فناوری و تکنولوژی",
    "💰 اقتصاد": "اخبار اقتصاد و بازار",
    "🚨 حوادث": "اخبار حوادث و رویدادها",
    "🏛️ سیاست": "اخبار سیاسی",
    "🎬 سرگرمی": "اخبار سینما هنر و سرگرمی"
}

# =====================================
# دریافت اخبار
# =====================================

def get_feed_url(query):
    params = urllib.parse.urlencode({
        "q": query,
        "hl": "fa",
        "gl": "AF",
        "ceid": "AF:fa"
    })
    return "https://news.google.com/rss/search?" + params


def fetch_feed(category, query):
    url = get_feed_url(query)

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 GolranTimes/1.0"}
    )

    try:
        with urllib.request.urlopen(request, timeout=25) as response:
            data = response.read()

        root = ET.fromstring(data)
        items = root.findall(".//item")

        results = []

        for item in items[:12]:
            title = item.findtext("title", "").strip()
            link = item.findtext("link", "").strip()
            pub_date = item.findtext("pubDate", "")

            if not title or not link:
                continue

            try:
                published = parsedate_to_datetime(pub_date)
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                timestamp = published.timestamp()
            except Exception:
                timestamp = 0

            results.append({
                "category": category,
                "title": title,
                "link": link,
                "timestamp": timestamp
            })

        return results

    except Exception as e:
        print(f"خطا در دریافت {category}: {e}")
        return []


# =====================================
# مدیریت خبرهای تکراری
# =====================================

def load_state():
    try:
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    except Exception:
        return set()


def save_state(published):
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(list(published)[-3000:], f, ensure_ascii=False)


def news_hash(news):
    value = news["link"] or news["title"]
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


# =====================================
# ارسال پیام تلگرام
# =====================================

def send_telegram(news):
    title = html.escape(news["title"])

    message = (
        f"<b>🔴 گلران تایمز | GOLRAN TIMES</b>\n\n"
        f"<b>{news['category']}</b>\n\n"
        f"📰 <b>{title}</b>\n\n"
        f"🔗 <a href=\"{html.escape(news['link'], quote=True)}\">منبع خبر</a>\n\n"
        f"━━━━━━━━━━━━━━\n"
        f"📡 @GolranTimes"
    )

    payload = json.dumps({
        "chat_id": CHANNEL,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False
    }).encode("utf-8")

    request = urllib.request.Request(
        BASE_URL,
        data=payload,
        headers={"Content-Type": "application/json"}
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))

        if result.get("ok"):
            print("خبر منتشر شد:", news["title"])
            return True

        print("خطای تلگرام:", result)
        return False

    except Exception as e:
        print("خطا در ارسال:", e)
        return False


# =====================================
# اجرای اصلی ربات
# =====================================

def main():
    print("================================")
    print("ربات گلران تایمز شروع شد")
    print("================================")

    published = load_state()
    all_news = []

    for category, query in CATEGORIES.items():
        print("دریافت:", category)

        news_list = fetch_feed(category, query)
        all_news.extend(news_list)

        time.sleep(1)

    print("تعداد خبرهای دریافت‌شده:", len(all_news))

    # مرتب‌سازی بر اساس تاریخ انتشار
    all_news.sort(
        key=lambda x: x["timestamp"],
        reverse=True
    )

    sent = 0

    for news in all_news:
        if sent >= MAX_NEWS_PER_RUN:
            break

        identifier = news_hash(news)

        if identifier in published:
            continue

        if send_telegram(news):
            published.add(identifier)
            save_state(published)
            sent += 1
            time.sleep(2)

    print("تعداد خبرهای منتشرشده:", sent)
    print("ربات گلران تایمز پایان یافت.")


if __name__ == "__main__":
    main()
