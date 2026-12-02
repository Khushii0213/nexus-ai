"""Brave search and optional bounded HTTPS page reads with pinned public IPs."""

import asyncio
import http.client
import ipaddress
import os
import socket
import ssl
import urllib.parse
import urllib.robotparser
from html.parser import HTMLParser
import httpx

AGENT = "NexusResearch/1.0"


def checked(url):
    u = urllib.parse.urlsplit(url)
    if (
        u.scheme != "https"
        or not u.hostname
        or u.username
        or u.password
        or u.port not in (None, 443)
    ):
        raise ValueError("Only public HTTPS sources on port 443 are supported.")
    answers = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in answers]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        raise ValueError("Private and reserved addresses are blocked.")
    return u, str(ips[0])


def read_url(url):
    u, ip = checked(url)
    conn = http.client.HTTPSConnection(
        u.hostname, timeout=3, context=ssl.create_default_context()
    )
    raw = socket.create_connection((ip, 443), timeout=3)
    try:
        conn.sock = ssl.create_default_context().wrap_socket(
            raw, server_hostname=u.hostname
        )
        target = urllib.parse.urlunsplit(("", "", u.path or "/", u.query, ""))
        conn.request(
            "GET", target, headers={"User-Agent": AGENT, "Accept-Encoding": "identity"}
        )
        r = conn.getresponse()
        data = r.read(200001)
        if len(data) > 200000:
            raise ValueError("Page too large.")
        return r.status, r.headers.get_content_type(), data.decode("utf8", "replace")
    finally:
        conn.close()
        raw.close()


class Visible(HTMLParser):
    def __init__(self):
        super().__init__()
        self.skip = 0
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script", "noscript"):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script", "noscript"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip())


def fetch_page(url):
    origin = urllib.parse.urlsplit(url)
    status, _, rules = read_url(
        urllib.parse.urlunsplit((origin.scheme, origin.netloc, "/robots.txt", "", ""))
    )
    robot = urllib.robotparser.RobotFileParser()
    if status == 200:
        robot.parse(rules.splitlines())
    if status != 404 and (
        status != 200
        or not robot.can_fetch(AGENT, url)
        or robot.crawl_delay(AGENT)
        or robot.request_rate(AGENT)
    ):
        return ""
    status, mime, html = read_url(url)
    if status != 200 or mime not in ("text/html", "text/plain"):
        return ""
    parser = Visible()
    parser.feed(html)
    return " ".join(parser.parts)[:1800]


async def search(query):
    key = os.getenv("BRAVE_SEARCH_KEY")
    if not key:
        raise ValueError("Set BRAVE_SEARCH_KEY on the server to enable web research.")
    async with httpx.AsyncClient(timeout=10, trust_env=False) as client:
        result = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": 4},
            headers={"X-Subscription-Token": key},
        )
        result.raise_for_status()
        hits = result.json().get("web", {}).get("results", [])
    sources = []
    for hit in hits[:4]:
        url = hit.get("url", "")
        if not url.startswith("https://"):
            continue
        body = hit.get("description", "")
        if os.getenv("FETCH_PAGES") == "1":
            try:
                body = await asyncio.to_thread(fetch_page, url) or body
            except (ValueError, OSError, http.client.HTTPException):
                pass
        sources.append(dict(name=hit["title"], url=url, text=body[:1800], kind="web"))
    return sources
