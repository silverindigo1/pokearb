from __future__ import annotations

import html
import logging
from abc import ABC, abstractmethod
from datetime import date

from ..config import Shop
from ..http import PoliteSession
from ..models import Offer

log = logging.getLogger(__name__)

THUMB_WIDTH = 480


def picture_url(raw) -> str | None:
    """A shop picture address that is safe to put in a page, or None.

    Only https addresses are kept. Shopify's image server resizes on request,
    so its pictures are asked for at card size instead of full size, which
    spares both the reader's data and the shop's bandwidth.
    """
    if not isinstance(raw, str):
        return None
    url = raw.strip()
    if url.startswith("//"):
        url = "https:" + url
    if not url.startswith("https://") or len(url) > 600 or any(c in url for c in '"<>\\ \n\t'):
        return None
    if ("cdn.shopify.com" in url or "/cdn/shop/" in url) and "width=" not in url:
        url += ("&" if "?" in url else "?") + f"width={THUMB_WIDTH}"
    return url


class ShopAdapter(ABC):
    """One adapter per storefront technology, not per shop."""

    def __init__(self, shop: Shop, session: PoliteSession):
        self.shop = shop
        self.session = session
        self.session.set_host_delay(shop.base_url, shop.min_delay)

    @abstractmethod
    def fetch_offers(self) -> list[Offer]:
        """Return every listing in the shop. Filtering happens downstream."""

    def make_offer(
        self,
        *,
        title: str,
        url: str,
        amount: float,
        in_stock: bool,
        currency: str | None = None,
        image: str | None = None,
    ) -> Offer:
        return Offer(
            shop_key=self.shop.key,
            shop_name=self.shop.name,
            country=self.shop.country,
            currency=(currency or self.shop.currency).upper(),
            amount=round(float(amount), 2),
            in_stock=bool(in_stock),
            # WooCommerce returns "Sword &amp; Shield"; left encoded it became
            # a set called "Amp Darkness Ablaze".
            title=html.unescape(title).strip(),
            url=url,
            captured_at=date.today().isoformat(),
            image=picture_url(image),
        )
