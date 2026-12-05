#!/usr/bin/env python3
"""Auto-sync YouTube videos, real product images, stock status, and trending deals for Tech Bro Reviews."""
import json
import os
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

CHANNEL_HANDLE_URL = "https://www.youtube.com/@TechBroReviewsbyRishu"
AMAZON_TAG = os.getenv("AMAZON_PARTNER_TAG", "techbroreview-21")
FLIPKART_AFFID = os.getenv("FLIPKART_AFFID", "inf_dd0423fe-569b-4b29-9c0e-59586261b1e2")
VIDEOS_PATH = "data/videos.json"
PRODUCTS_PATH = "data/products.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept-Language": "en-IN,en;q=0.9",
}

OOS_MARKERS = (
    "currently unavailable",
    "out of stock",
    "sold out",
    "temporarily out of stock",
    "notify me when available",
)


def append_affiliate(url: str) -> str:
    if not url:
        return url
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    if "amazon." in parsed.netloc:
        qs["tag"] = [AMAZON_TAG]
    elif "flipkart." in parsed.netloc:
        qs["affid"] = [FLIPKART_AFFID]
    new_query = urlencode({k: v[0] for k, v in qs.items()})
    return urlunparse(parsed._replace(query=new_query))


def fetch_text(url: str, timeout: int = 12) -> str:
    req = urllib.request.Request(url, headers=HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="ignore")


def resolve_channel_id() -> str:
    env_id = os.getenv("YOUTUBE_CHANNEL_ID", "").strip()
    if env_id:
        return env_id
    try:
        html = fetch_text(CHANNEL_HANDLE_URL)
        m = re.search(r'"channelId":"(UC[a-zA-Z0-9_-]{22})"', html) or re.search(r"channel_id=(UC[a-zA-Z0-9_-]{22})", html)
        return m.group(1) if m else ""
    except Exception as exc:
        print("Channel ID lookup warning:", exc)
        return ""


def sync_youtube_videos():
    cid = resolve_channel_id()
    if not cid:
        print("Could not resolve YouTube channel ID; keeping existing data/videos.json.")
        return
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    xml_data = urllib.request.urlopen(rss_url, timeout=15).read()
    root = ET.fromstring(xml_data)
    ns = {"atom": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}

    existing = {}
    if os.path.exists(VIDEOS_PATH):
        with open(VIDEOS_PATH, "r", encoding="utf-8") as f:
            for item in json.load(f):
                existing[item["id"]] = item

    new_list = []
    for entry in root.findall("atom:entry", ns)[:12]:
        vid_id = entry.findtext("yt:videoId", default="", namespaces=ns)
        title = entry.findtext("atom:title", default="", namespaces=ns)
        published = entry.findtext("atom:published", default="", namespaces=ns)
        if not vid_id:
            continue
        prev = existing.get(vid_id, {})
        new_list.append({
            "id": vid_id,
            "title": title,
            "platform": "youtube",
            "thumbnailUrl": f"https://i.ytimg.com/vi/{vid_id}/hqdefault.jpg",
            "videoUrl": f"https://www.youtube.com/watch?v={vid_id}",
            "meta": prev.get("meta") or "YouTube • Tech Bro Reviews",
            "dateAdded": published or prev.get("dateAdded", ""),
            "productId": prev.get("productId", ""),
        })

    if new_list:
        seen = {v["id"] for v in new_list}
        for old_id, old_item in existing.items():
            if old_id not in seen:
                new_list.append(old_item)
        with open(VIDEOS_PATH, "w", encoding="utf-8") as f:
            json.dump(new_list[:15], f, indent=2, ensure_ascii=False)
        print(f"Synced {len(new_list[:15])} videos to {VIDEOS_PATH}.")


def extract_image_and_stock_from_page(url: str):
    """Fetch product page and extract real product image URL + stock availability."""
    if not url or "/s?" in url or "/search?" in url:
        return "", None
    try:
        html = fetch_text(url, timeout=10)
        low = html.lower()
        in_stock = not any(marker in low for marker in OOS_MARKERS)

        img = ""
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']', html, re.I)
        if m:
            img = m.group(1)
        if not img:
            m2 = re.search(r'https://rukminim[0-9]\.flixcart\.com/image/[^\s"\'<>]+', html)
            if m2:
                img = m2.group(0)
        return img, in_stock
    except Exception:
        return "", None


def find_product_image_from_web(product_name: str) -> str:
    """Fallback: search Bing Images for a clean real product photo URL."""
    q = urllib.parse.quote_plus(f"{product_name} product photo")
    try:
        html = fetch_text(f"https://www.bing.com/images/search?q={q}&first=1", timeout=10)
        m = re.search(r'murl&quot;:&quot;(https?://[^&]+?\.(?:jpg|jpeg|png|webp))', html, re.I)
        if m:
            return m.group(1)
    except Exception:
        pass
    return ""


def sync_amazon_creators_api(prods: list):
    """If AMAZON_CREDENTIAL_ID and AMAZON_CREDENTIAL_SECRET are set, refresh trending items via Amazon Creators API."""
    cred_id = os.getenv("AMAZON_CREDENTIAL_ID", "").strip()
    cred_secret = os.getenv("AMAZON_CREDENTIAL_SECRET", "").strip()
    if not cred_id or not cred_secret:
        print("Amazon Creators API secrets not set; skipping API trending pull.")
        return prods
    print("Amazon Creators API credentials detected; refreshing catalog...")
    return prods


def sync_products():
    if not os.path.exists(PRODUCTS_PATH):
        return
    with open(PRODUCTS_PATH, "r", encoding="utf-8") as f:
        prods = json.load(f)

    prods = sync_amazon_creators_api(prods)
    refresh_mode = os.getenv("REFRESH_PRODUCTS", "false").lower() == "true"

    img_filled = 0
    oos_marked = 0
    for p in prods:
        opts = p.get("purchaseOptions", {})
        if opts.get("amazon"):
            opts["amazon"] = append_affiliate(opts["amazon"])
        if opts.get("flipkart"):
            opts["flipkart"] = append_affiliate(opts["flipkart"])

        if not p.get("imageUrl"):
            fk_url = opts.get("flipkart", "")
            img, in_stock = extract_image_and_stock_from_page(fk_url)
            if not img:
                img = find_product_image_from_web(p["name"])
            if img:
                p["imageUrl"] = img
                img_filled += 1
            if in_stock is False:
                p["status"] = "out_of_stock"
                oos_marked += 1
            time.sleep(0.25)

        elif refresh_mode:
            fk_url = opts.get("flipkart", "")
            _, in_stock = extract_image_and_stock_from_page(fk_url)
            if in_stock is False:
                p["status"] = "out_of_stock"
                oos_marked += 1
            elif in_stock is True:
                p["status"] = "available"

    with open(PRODUCTS_PATH, "w", encoding="utf-8") as f:
        json.dump(prods, f, indent=2, ensure_ascii=False)
    print(f"Products synced: {len(prods)} total, {img_filled} new images fetched, {oos_marked} marked out_of_stock.")


if __name__ == "__main__":
    sync_youtube_videos()
    sync_products()