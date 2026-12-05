#!/usr/bin/env python3
"""Auto-sync latest YouTube videos (and optional Amazon Creators API deals) for Tech Bro Reviews."""
import json
import os
import re
import urllib.request
import xml.etree.ElementTree as ET
from urllib.parse import urlparse, parse_qs, urlencode, urlunparse

CHANNEL_HANDLE_URL = "https://www.youtube.com/@TechBroReviewsbyRishu"
AMAZON_TAG = os.getenv("AMAZON_PARTNER_TAG", "techbroreview-21")
FLIPKART_AFFID = os.getenv("FLIPKART_AFFID", "inf_dd0423fe-569b-4b29-9c0e-59586261b1e2")
VIDEOS_PATH = "data/videos.json"
PRODUCTS_PATH = "data/products.json"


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


def resolve_channel_id() -> str:
    env_id = os.getenv("YOUTUBE_CHANNEL_ID", "").strip()
    if env_id:
        return env_id
    req = urllib.request.Request(CHANNEL_HANDLE_URL, headers={"User-Agent": "Mozilla/5.0"})
    html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", errors="ignore")
    m = re.search(r'"channelId":"(UC[a-zA-Z0-9_-]{22})"', html)
    if not m:
        m = re.search(r'channel_id=(UC[a-zA-Z0-9_-]{22})', html)
    return m.group(1) if m else ""


def sync_youtube_videos():
    cid = resolve_channel_id()
    if not cid:
        print("Could not resolve YouTube channel ID; keeping existing data/videos.json.")
        return
    rss_url = f"https://www.youtube.com/feeds/videos.xml?channel_id={cid}"
    xml_data = urllib.request.urlopen(rss_url, timeout=15).read()
    root = ET.fromstring(xml_data)
    ns = {
        "atom": "http://www.w3.org/2005/Atom",
        "yt": "http://www.youtube.com/xml/schemas/2015",
    }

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
            "productId": prev.get("productId", "")
        })

    if new_list:
        # Keep any older curated videos not in the latest 12 RSS entries
        seen = {v["id"] for v in new_list}
        for old_id, old_item in existing.items():
            if old_id not in seen:
                new_list.append(old_item)
        with open(VIDEOS_PATH, "w", encoding="utf-8") as f:
            json.dump(new_list[:15], f, indent=2, ensure_ascii=False)
        print(f"Updated {VIDEOS_PATH} with {len(new_list[:15])} videos.")


def normalize_product_links():
    if not os.path.exists(PRODUCTS_PATH):
        return
    with open(PRODUCTS_PATH, "r", encoding="utf-8") as f:
        prods = json.load(f)
    for p in prods:
        opts = p.get("purchaseOptions", {})
        if opts.get("amazon"):
            opts["amazon"] = append_affiliate(opts["amazon"])
        if opts.get("flipkart"):
            opts["flipkart"] = append_affiliate(opts["flipkart"])
    with open(PRODUCTS_PATH, "w", encoding="utf-8") as f:
        json.dump(prods, f, indent=2, ensure_ascii=False)


if __name__ == "__main__":
    sync_youtube_videos()
    normalize_product_links()
