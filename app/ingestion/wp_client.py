"""EXTRACT: talks to the WordPress REST API. Knows nothing about cleaning."""
import time

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from app.config import settings
from app.logger import get_logger

log = get_logger(__name__)


class WordPressClient:
    def __init__(self, base_url: str = settings.wp_base_url):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()                       # reuses connection
        self.session.headers["User-Agent"] = settings.user_agent
        retry = Retry(
            total=settings.max_retries,
            backoff_factor=1,                                   # wait 1s, 2s, 4s...
            status_forcelist=[429, 500, 502, 503, 504],
            allowed_methods=["GET"],
        )
        self.session.mount("https://", HTTPAdapter(max_retries=retry))

    def fetch_all(self, post_type: str) -> list[dict]:
        """Fetch every item of a post type, following pagination."""
        items: list[dict] = []
        page = 1
        while True:
            resp = self.session.get(
                f"{self.base_url}/{post_type}",
                params={"per_page": 100, "page": page, "_fields": settings.wp_fields},
                timeout=settings.request_timeout,
            )
            if resp.status_code == 400 and page > 1:            # past the last page
                break
            resp.raise_for_status()

            batch = resp.json()
            items.extend(batch)
            total_pages = int(resp.headers.get("X-WP-TotalPages", 1))
            log.info("%s: page %d/%d -> %d items", post_type, page, total_pages, len(batch))

            if page >= total_pages:
                break
            page += 1
            time.sleep(settings.request_delay)
        return items

    def fetch_html(self, url: str) -> str:
        """Download a rendered page (for content the theme renders outside the REST API)."""
        resp = self.session.get(url, timeout=settings.request_timeout)
        resp.raise_for_status()
        log.info("html: %s -> %d bytes", url, len(resp.text))
        time.sleep(settings.request_delay)
        return resp.text
