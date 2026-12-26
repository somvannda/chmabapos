"""Building blocks for guide videos: a video is a list of beats.

Keep a video near 60 seconds: about nine beats and 130 spoken words. Name every
button exactly as the app shows it. ``python film.py <slug> --time`` prints the
length without filming.
"""
from __future__ import annotations

import re
import time

from film import Beat, Scene, call

COFFEE = ("guide-demo@example.com", "guide-demo-password")
RESTAURANT = ("restaurant-demo@example.com", "restaurant-demo-password")
MART = ("mart-demo@example.com", "mart-demo-password")
ELECTRONICS = ("electronics-demo@example.com", "electronics-demo-password")
RETAIL = ("retail-demo@example.com", "retail-demo-password")
SHOP = ("shop-guide-demo@example.com", "shop-guide-demo-password")


def card(title: str, km: str, note: str = "") -> str:
    return f"""
    <div style="position:fixed;inset:0;background:#17181c;color:#fff;display:flex;flex-direction:column;justify-content:space-between;padding:72px 84px;font-family:Inter,Niradei,'Noto Sans Khmer Web',sans-serif">
      <div style="display:flex;align-items:center;gap:14px;font-size:24px;font-weight:800;letter-spacing:-.04em">
        <svg width="40" height="40" viewBox="0 0 64 64"><rect width="64" height="64" rx="20" fill="#c4f27c"/><g fill="none" stroke="#17181c" stroke-width="5"><circle cx="32" cy="32" r="9.5"/><circle cx="54" cy="24" r="8"/></g></svg>chmaba
      </div>
      <div style="max-width:980px">
        <div style="font-size:68px;line-height:1.08;font-weight:800;letter-spacing:-.04em;text-wrap:balance">{title}</div>
        <div lang="km" style="margin-top:22px;letter-spacing:0;font-size:36px;line-height:1.5;font-weight:600;color:#c4f27c">{km}</div>
      </div>
      <div style="font-size:22px;color:#b9bac4">{note}</div>
    </div>"""


def button(name: str):
    return lambda page: page.get_by_role("button", name=name, exact=True).first


def coach(name: str):
    return lambda page: page.locator(f'[data-coach="{name}"]').first


def tile(text: str):
    return lambda page: page.locator('[data-coach="pos-product"]', has_text=text).first


def clear_held(api) -> None:
    for order in api("GET", "/held-orders") or []:
        api("DELETE", f"/held-orders/{order['id']}")


def found(text: str):
    """A hit in the list that drops down under the register's search box."""
    return lambda page: page.locator("main button:not([data-coach])", has_text=text).first


def option(name: str):
    return lambda page: page.get_by_role("option", name=name, exact=True).first


def menu(name: str):
    return lambda page: page.locator("aside").get_by_role("button", name=name).first


def window(page):
    """The open dialog; menus and rows behind it are out of reach."""
    return page.locator(".fixed.inset-0").last


def inside(name: str):
    return lambda page: window(page).get_by_role("button", name=name, exact=True).last


def field(label: str):
    """The box under a label, in the open dialog if there is one."""
    pattern = re.compile(r"^\s*" + re.escape(label))

    def find(page):
        return page.locator("label", has_text=pattern).last.locator("input, textarea").first

    return find


def dropdown(label: str):
    pattern = re.compile(r"^\s*" + re.escape(label))
    return lambda page: page.locator("label", has_text=pattern).last.locator("button").first


def row(text: str, action: str):
    """A button on the table row that names this item."""
    return lambda page: page.get_by_role("row").filter(has_text=text).first.get_by_role("button", name=action, exact=True).first


def section(name: str):
    return lambda page: page.locator("main aside").get_by_role("button", name=name, exact=True).first


def words(text: str, up: int = 0):
    """Some text on the page, or the box around it."""
    return lambda page: page.get_by_text(text, exact=True).last.locator("xpath=" + "/".join([".."] * up) if up else "xpath=.")


def hint(placeholder: str):
    """A box in the open dialog, by the grey text inside it."""
    return lambda page: window(page).get_by_placeholder(placeholder).last


def box(label: str):
    return lambda page: page.locator("label", has_text=label).first


def line(number: int = 1):
    return lambda page: page.get_by_role("row").nth(number)


def pay() -> list[Beat]:
    return [
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete the sale.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1800),
    ]


def refund(reason: str) -> list[Beat]:
    return [
        tap("Press More actions.", "ចុច More actions។", button("More actions")),
        tap("Choose Refund.", "ជ្រើសរើស Refund។", lambda page: page.get_by_text("Refund", exact=True).last),
        fill("Say why.", "សរសេរមូលហេតុ។", lambda page: window(page).locator("textarea, input[type=text], input:not([type])").last, reason),
        tap("And refund. The stock goes back too.", "រួចចុច Refund។ ស្តុកត្រឡប់មកវិញដែរ។", lambda page: window(page).get_by_role("button", name=re.compile(r"^Refund \$")).last, settle=1500),
    ]


def open_shift(api) -> None:
    if not api("GET", "/shifts/open"):
        api("POST", "/shifts/open", {"opening_float": "50"})


# Beats that recur in many videos.
def go(name: str, say: str | None = None, km: str | None = None, **more) -> Beat:
    return Beat(say or f"Open {name}.", km or f"ចុច {name}។", target=menu(name), zoom=1.2, settle=1500, **more)


def tap(say: str, km: str, target, zoom: float = 1.3, **more) -> Beat:
    return Beat(say, km, target=target, zoom=zoom, **more)


def look(say: str, km: str, target, zoom: float = 1.3, **more) -> Beat:
    return Beat(say, km, target=target, zoom=zoom, click=False, **more)


def fill(say: str, km: str, target, text: str, zoom: float = 1.3, **more) -> Beat:
    return Beat(say, km, target=target, typed=text, zoom=zoom, **more)


def opening(say: str, km: str, title: str, title_km: str) -> Beat:
    return Beat(say, km, card=card(title, title_km, "chmaba.com/guides"), hold=0.3)


def ending(say: str, km: str, title: str, title_km: str) -> Beat:
    return Beat(say, km, card=card(title, title_km, "chmaba.com/guides · t.me/chmabapos"), hold=0.6)
