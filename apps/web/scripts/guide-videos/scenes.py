"""Every guide video, by guide slug. The words and taps are in ``shops/``."""
from __future__ import annotations

from shops import coffee, electronics, every_shop, mart, restaurant, retail

SCENES = {slug: scene for shop in (coffee, restaurant, mart, electronics, retail, every_shop) for slug, scene in shop.SCENES.items()}
