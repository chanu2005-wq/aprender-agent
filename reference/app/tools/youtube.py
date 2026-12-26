import os, re, httpx

API = "https://www.googleapis.com/youtube/v3/"
CACHE: dict[str, list] = {}  # search quota is small

def minutes(iso: str) -> int:
    d, h, m, s = (int(x or 0) for x in re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso).groups())
    return d * 1440 + h * 60 + m + round(s / 60)

async def search(query: str) -> list[dict]:
    key = query.lower().strip()
    if key not in CACHE:
        auth = {"key": os.environ["YOUTUBE_API_KEY"]}
        async with httpx.AsyncClient(base_url=API, timeout=15) as c:
            r = await c.get("search", params={**auth, "q": query, "part": "id", "type": "video", "maxResults": 4, "safeSearch": "strict"})
            r.raise_for_status()
            ids = ",".join(i["id"]["videoId"] for i in r.json()["items"])
            v = await c.get("videos", params={**auth, "id": ids, "part": "snippet,contentDetails"})
            v.raise_for_status()
        CACHE[key] = [{"id": i["id"], "title": i["snippet"]["title"], "source": i["snippet"]["channelTitle"],
                       "minutes": minutes(i["contentDetails"]["duration"]),
                       "url": "https://www.youtube.com/watch?v=" + i["id"]} for i in v.json()["items"]]
    return CACHE[key]
