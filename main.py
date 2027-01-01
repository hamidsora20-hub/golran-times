
import os
import re
import json
import time
import html
import hashlib
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET

from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse


# ==========================================
# تنظیمات اصلی
# ==========================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL = "@GolranTimes"

RSS_URLS = [
    "https://tolonews.com/rss.xml",
    "https://www.tolonews.com/rss.xml",
]

STATE_FILE = "published.json"

MAX_NEWS_PER_RUN = 5
MAX_AGE_HOURS = 48

TELEGRAM_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/rss+xml, application/xml, text/xml, */*",
    "Accept-Language": "fa,ps;q=0.9,en;q=0.5",
    "Connection": "close",
}


# ==========================================
# دسته‌بندی خبرها
# ==========================================

CATEGORY_KEYWORDS = {
    "⚽ ورزش": [
        "فوتبال", "ورزش", "تیم ملی", "بازیکن", "مسابقه",
        "لیگ", "جام", "کریکت", "ورزشکار", "گل"
    ],

    "💻 تکنولوژی": [
        "تکنولوژی", "فناوری", "انترنت", "هوش مصنوعی",
        "موبایل", "کمپیوتر", "دیجیتال", "سایبری"
    ],

    "💰 اقتصاد": [
        "اقتصاد", "پول", "بازار", "بانک", "تجارت",
        "سرمایه", "قیمت", "صادرات", "واردات", "کار"
    ],

    "🚨 حوادث": [
        "حادثه", "زلزله", "سیلاب", "انفجار", "آتش",
        "تلفات", "تصادف", "طوفان", "باران"
    ],

    "🌍 سیاست و جهان": [
        "دولت", "حکومت", "وزیر", "رئیس جمهور",
        "سیاست", "سازمان ملل", "جهان", "کشور",
        "مذاکرات", "پارلمان"
    ],

    "🎬 سرگرمی": [
        "سینما", "هنرمند", "فیلم", "موسیقی",
        "فرهنگ", "بازیگر", "سرگرمی"
    ],
}


# ==========================================
# پاک‌سازی متن
# ==========================================

def clean_text(value):
    if not value:
        return ""

    value = html.unescape(str(value))
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\s+", " ", value)

    return value.strip()


# ==========================================
# بررسی زبان دری و پشتو
# ==========================================

def is_dari_or_pashto(text):
    if not text:
        return False

    letters = re.findall(r"[A-Za-z\u0600-\u06FF]", text)

    if not letters:
        return False

    arabic_letters = re.findall(r"[\u0600-\u06FF]", text)

    ratio = len(arabic_letters) / len(letters)

    return ratio >= 0.45


# ==========================================
# بررسی دامنه رسمی طلوع‌نیوز
# ==========================================

def is_official_source(link):
    try:
        hostname = urlparse(link).hostname

        if not hostname:
            return False

        hostname = hostname.lower()

        return (
            hostname == "tolonews.com"
            or hostname.endswith(".tolonews.com")
        )

    except Exception:
        return False


# ==========================================
# رد کردن خبرهای نامعتبر
# ==========================================

def is_valid_news(title, link):
    if not title or not link:
        return False

    if len(title) < 12 or len(title) > 300:
        return False

    if not is_official_source(link):
        return False

    if not is_dari_or_pashto(title):
        return False

    blocked_words = [
        "youtube.com",
        "youtu.be",
        "facebook.com",
        "instagram.com",
        "tiktok.com",
        "twitter.com",
        "x.com",
        "subscribe",
        "اشتراک کنید",
        "ویدیو را ببینید",
    ]

    combined = (title + " " + link).lower()

    for word in blocked_words:
        if word in combined:
            return False

    return True


# ==========================================
# تشخیص دسته خبر
# ==========================================

def detect_category(title, description=""):
    text = (title + " " + description).lower()

    for category, keywords in CATEGORY_KEYWORDS.items():
        for keyword in keywords:
            if keyword.lower() in text:
                return category

    return "🇦🇫 افغانستان"


# ==========================================
# دریافت تاریخ خبر
# ==========================================

def get_news_date(item):
    date_text = (
        item.findtext("pubDate")
        or item.findtext("{http://purl.org/dc/elements/1.1/}date")
        or ""
    )

    if not date_text:
        return None

    try:
        date_value = parsedate_to_datetime(date_text)

        if date_value.tzinfo is None:
            date_value = date_value.replace(tzinfo=timezone.utc)

        return date_value.astimezone(timezone.utc)

    except Exception:
        try:
            date_value = datetime.fromisoformat(
                date_text.replace("Z", "+00:00")
            )

            if date_value.tzinfo is None:
                date_value = date_value.replace(tzinfo=timezone.utc)

            return date_value.astimezone(timezone.utc)

        except Exception:
            return None


# ==========================================
# دریافت RSS از طلوع‌نیوز
# ==========================================

def fetch_rss(url):
    request = urllib.request.Request(
        url,
        headers=HEADERS
    )

    with urllib.request.urlopen(request, timeout=30) as response:
        content = response.read()

    return ET.fromstring(content)


def fetch_news():
    root = None
    successful_url = None

    for url in RSS_URLS:
        try:
            print("در حال دریافت RSS:", url)

            root = fetch_rss(url)
            successful_url = url

            print("RSS با موفقیت دریافت شد.")
            break

        except Exception as error:
            print("خطا در دریافت:", url)
            print("جزئیات:", error)

    if root is None:
        print("هیچ‌کدام از آدرس‌های RSS قابل دریافت نبودند.")
        return []

    items = root.findall(".//item")

    if not items:
        print("هیچ خبر RSS پیدا نشد.")
        return []

    print("تعداد خبرهای موجود در RSS:", len(items))
    print("منبع فعال:", successful_url)

    news_list = []

    now = datetime.now(timezone.utc)
    oldest_allowed = now - timedelta(hours=MAX_AGE_HOURS)

    for item in items:
        title = clean_text(item.findtext("title", ""))
        link = clean_text(item.findtext("link", ""))

        description = clean_text(
            item.findtext("description", "")
        )

        published = get_news_date(item)

        if not is_valid_news(title, link):
            continue

        if published is None:
            print("خبر بدون تاریخ معتبر رد شد:", title)
            continue

        if published < oldest_allowed or published > now + timedelta(hours=1):
            continue

        category = detect_category(title, description)

        news_list.append({
            "title": title,
            "link": link,
            "description": description,
            "date": published.isoformat(),
            "category": category,
        })

    news_list.sort(
        key=lambda news: news["date"],
        reverse=True
    )

    print("تعداد خبرهای معتبر دریافت‌شده:", len(news_list))

    return news_list


# ==========================================
# ذخیره خبرهای منتشرشده
# ==========================================

def load_state():
    if not os.path.exists(STATE_FILE):
        return []

    try:
        with open(STATE_FILE, "r", encoding="utf-8") as file:
            data = json.load(file)

        if isinstance(data, list):
            return data

        return []

    except Exception:
        return []


def save_state(published):
    with open(STATE_FILE, "w", encoding="utf-8") as file:
        json.dump(
            published[-5000:],
            file,
            ensure_ascii=False,
            indent=2
        )


def news_hash(link):
    return hashlib.sha256(
        link.encode("utf-8")
    ).hexdigest()


# ==========================================
# ارسال خبر به تلگرام
# ==========================================

def send_telegram(news):
    title = html.escape(news["title"])
    category = html.escape(news["category"])
    link = html.escape(news["link"], quote=True)

    message = (
        f"{category}\n\n"
        f"<b>{title}</b>\n\n"
        f"🔗 <a href=\"{link}\">ادامه خبر در طلوع‌نیوز</a>\n\n"
        f"📢 <b>گلران تایمز</b>\n"
        f"@GolranTimes"
    )

    payload = {
        "chat_id": CHANNEL,
        "text": message,
        "parse_mode": "HTML",
        "disable_web_page_preview": False,
    }

    data = json.dumps(payload).encode("utf-8")

    request = urllib.request.Request(
        TELEGRAM_URL,
        data=data,
        headers={
            "Content-Type": "application/json",
            "User-Agent": "GolranTimesBot/1.0",
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result = json.loads(response.read().decode("utf-8"))

        if result.get("ok"):
            print("خبر با موفقیت منتشر شد:", news["title"])
            return True

        print("خطای تلگرام:", result)
        return False

    except Exception as error:
        print("خطا در ارسال تلگرام:", error)
        return False


# ==========================================
# اجرای اصلی ربات
# ==========================================

def main():
    print("================================")
    print("ربات گلران تایمز شروع شد")
    print("منبع: TOLOnews")
    print("زبان: دری و پشتو")
    print("================================")

    published = load_state()
    news_list = fetch_news()

    if not news_list:
        print("خبر معتبر جدیدی دریافت نشد.")

    published_set = set(published)

    sent_count = 0

    for news in news_list:
        if sent_count >= MAX_NEWS_PER_RUN:
            break

        news_id = news_hash(news["link"])

        if news_id in published_set:
            continue

        success = send_telegram(news)

        if success:
            published.append(news_id)
            published_set.add(news_id)

            sent_count += 1

            time.sleep(2)

        else:
            print("ارسال خبر ناموفق بود؛ خبر در فهرست منتشرشده ثبت نشد.")

    save_state(published)

    print("================================")
    print("تعداد خبرهای منتشرشده:", sent_count)
    print("پایان اجرای گلران تایمز")
    print("================================")


if __name__ == "__main__":
    main()
