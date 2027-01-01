
import os
import re
import json
import time
import html
import hashlib
import urllib.request
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import urlparse

# =====================================
# تنظیمات اصلی گلران تایمز
# =====================================

TOKEN = os.environ["TELEGRAM_BOT_TOKEN"]
CHANNEL = "@GolranTimes"

RSS_URL = "https://www.tolonews.com/rss.xml"
STATE_FILE = "published.json"

MAX_NEWS_PER_RUN = 5
MAX_AGE_HOURS = 48

BASE_URL = f"https://api.telegram.org/bot{TOKEN}/sendMessage"

# =====================================
# کلمات دسته‌بندی خبرها
# =====================================

CATEGORY_KEYWORDS = {
    "⚽ ورزش": [
        "فوتبال", "ورزش", "بازیکن", "مسابقه", "لیگ",
        "تیم ملی", "کریکت", "والیبال", "بسکتبال",
        "کشتی", "قهرمانی", "جام جهانی", "مربی",
        "لوبه", "لوبې", "کرکټ", "فوټبال", "لوبغاړی",
        "اتلولۍ", "سیالۍ"
    ],

    "💻 تکنولوژی": [
        "تکنولوژی", "فناوری", "هوش مصنوعی", "اینترنت",
        "موبایل", "گوشی", "کمپیوتر", "دیجیتال",
        "ټکنالوژي", "کمپیوټر", "مصنوعي ځیرکتیا"
    ],

    "💰 اقتصاد": [
        "اقتصاد", "بازار", "قیمت", "تجارت", "سرمایه",
        "بانک", "دلار", "افغانی", "صادرات", "واردات",
        "اقتصادي", "سوداګرۍ", "بازار", "پانګونه"
    ],

    "🚨 حوادث": [
        "حادثه", "تصادف", "انفجار", "زلزله", "سیل",
        "آتش‌سوزی", "کشته", "زخمی", "حادثې", "چاودنه",
        "زلزله", "اورلګېدنه", "ټپیان", "مړه"
    ],

    "🏛️ سیاست": [
        "دولت", "رئیس جمهور", "وزیر", "پارلمان",
        "انتخابات", "سیاست", "مذاکرات", "سفارت",
        "حکومت", "سیاسي", "ولسمشر", "وزیر",
        "پارلمان", "ټاکنې", "ډیپلوماسي"
    ],

    "🎬 سرگرمی": [
        "سینما", "فیلم", "هنر", "موسیقی", "بازیگر",
        "خواننده", "فرهنگ", "تلویزیون", "سندرغاړی",
        "هنرمند", "کلتور", "فلم"
    ]
}

# =====================================
# پاک‌سازی عنوان
# =====================================

def clean_title(title):

    title = html.unescape(title)
    title = re.sub(r"<[^>]+>", "", title)
    title = re.sub(r"\s+", " ", title)

    return title.strip()


# =====================================
# بررسی زبان دری و پشتو
# =====================================

def is_dari_or_pashto(title):

    if not title:
        return False

    letters = [
        char for char in title
        if char.isalpha()
    ]

    if not letters:
        return False

    arabic_letters = [
        char for char in letters
        if (
            "\u0600" <= char <= "\u06ff"
            or "\u0750" <= char <= "\u077f"
            or "\u08a0" <= char <= "\u08ff"
            or "\ufb50" <= char <= "\ufdff"
            or "\ufe70" <= char <= "\ufeff"
        )
    ]

    ratio = len(arabic_letters) / len(letters)

    return ratio >= 0.45


# =====================================
# بررسی منبع خبر
# =====================================

def is_official_source(link):

    try:
        host = urlparse(link).hostname or ""
        host = host.lower()

        return (
            host == "tolonews.com"
            or host.endswith(".tolonews.com")
        )

    except Exception:
        return False


# =====================================
# حذف خبرهای نامعتبر
# =====================================

def is_valid_news(title, link):

    if not title or len(title) < 12:
        return False

    if len(title) > 300:
        return False

    if not is_official_source(link):
        print("رد شد؛ لینک غیررسمی:", link)
        return False

    if not is_dari_or_pashto(title):
        print("رد شد؛ زبان غیر دری و پشتو:", title)
        return False

    blocked = [
        "youtube",
        "facebook",
        "instagram",
        "tiktok",
        "twitter",
        "x.com",
        "مجموعه خبری تلویزیون",
        "ویدیو یوتیوب",
        "فیسبوک"
    ]

    lower_title = title.lower()

    for word in blocked:
        if word in lower_title:
            print("رد شد؛ عنوان نامعتبر:", title)
            return False

    return True


# =====================================
# تشخیص دسته خبر
# =====================================

def detect_category(title):

    lower_title = title.lower()

    for category, keywords in CATEGORY_KEYWORDS.items():

        for keyword in keywords:

            if keyword.lower() in lower_title:
                return category

    return "🇦🇫 افغانستان"


# =====================================
# دریافت RSS طلوع‌نیوز
# =====================================

def fetch_news():

    request = urllib.request.Request(
        RSS_URL,
        headers={
            "User-Agent": "Mozilla/5.0 GolranTimes/3.0"
        }
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            data = response.read()

        root = ET.fromstring(data)

        items = root.findall(".//item")

        results = []

        now = datetime.now(timezone.utc).timestamp()

        minimum_time = now - MAX_AGE_HOURS * 3600

        for item in items:

            title = clean_title(
                item.findtext("title", "")
            )

            link = item.findtext(
                "link", ""
            ).strip()

            pub_date = item.findtext(
                "pubDate", ""
            ).strip()

            if not is_valid_news(title, link):
                continue

            # بررسی تاریخ انتشار

            try:

                published = parsedate_to_datetime(pub_date)

                if published.tzinfo is None:
                    published = published.replace(
                        tzinfo=timezone.utc
                    )

                timestamp = published.timestamp()

            except Exception:

                print("رد شد؛ تاریخ نامعتبر:", title)
                continue

            if timestamp < minimum_time:
                print("رد شد؛ خبر قدیمی:", title)
                continue

            if timestamp > now + 3600:
                print("رد شد؛ تاریخ آینده:", title)
                continue

            results.append({
                "title": title,
                "link": link,
                "timestamp": timestamp,
                "category": detect_category(title)
            })

        return results

    except Exception as error:

        print("خطا در دریافت RSS طلوع‌نیوز:", error)

        return []


# =====================================
# مدیریت خبرهای منتشرشده
# =====================================

def load_state():

    try:

        with open(
            STATE_FILE,
            "r",
            encoding="utf-8"
        ) as file:

            return set(json.load(file))

    except Exception:

        return set()


def save_state(published):

    with open(
        STATE_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            list(published)[-3000:],
            file,
            ensure_ascii=False
        )


def news_hash(news):

    value = news["link"]

    return hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()


# =====================================
# ارسال خبر به تلگرام
# =====================================

def send_telegram(news):

    title = html.escape(news["title"])

    link = html.escape(
        news["link"],
        quote=True
    )

    message = (
        f"<b>🔴 گلران تایمز | GOLRAN TIMES</b>\n\n"
        f"<b>{news['category']}</b>\n\n"
        f"📰 <b>{title}</b>\n\n"
        f"🔗 <a href=\"{link}\">منبع خبر: طلوع‌نیوز</a>\n\n"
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
        headers={
            "Content-Type": "application/json"
        }
    )

    try:

        with urllib.request.urlopen(
            request,
            timeout=30
        ) as response:

            result = json.loads(
                response.read().decode("utf-8")
            )

        if result.get("ok"):

            print("خبر منتشر شد:", news["title"])

            return True

        print("خطای تلگرام:", result)

        return False

    except Exception as error:

        print("خطا در ارسال خبر:", error)

        return False


# =====================================
# اجرای اصلی
# =====================================

def main():

    print("================================")
    print("ربات گلران تایمز شروع شد")
    print("منبع: TOLOnews")
    print("زبان: دری و پشتو")
    print("================================")

    published = load_state()

    all_news = fetch_news()

    print(
        "تعداد خبرهای معتبر دریافت‌شده:",
        len(all_news)
    )

    all_news.sort(
        key=lambda news: news["timestamp"],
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

    print("================================")
    print("تعداد خبرهای منتشرشده:", sent)
    print("پایان اجرای گلران تایمز")
    print("================================")


if __name__ == "__main__":
    main()
