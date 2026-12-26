"""What each guide video says and does, one beat at a time.

Keep a video near 60 seconds: about nine beats and 130 spoken words. Name every
button exactly as the app shows it. ``python film.py <slug> --time`` prints the
length without filming.
"""
from __future__ import annotations

import re

from film import Beat, Scene

COFFEE = ("guide-demo@example.com", "guide-demo-password")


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


def option(name: str):
    return lambda page: page.get_by_role("option", name=name, exact=True).first


def menu(name: str):
    return lambda page: page.locator("aside").get_by_role("button", name=name).first


def first_sale() -> Scene:
    order_type = lambda page: page.locator("main").get_by_role("button", name=re.compile("^Takeaway")).first
    paid_by = lambda page: page.locator(".fixed").get_by_role("button", name=re.compile("^Cash")).first
    cash = lambda page: page.locator('.fixed input[type="number"], .fixed input[inputmode="decimal"]').first
    return Scene(
        *COFFEE,
        prepare=clear_held,
        beats=[
            Beat("A customer just walked in. Let's make your first sale!", "មានអតិថិជនចូលមកហើយ។ តោះលក់លើកដំបូងទាំងអស់គ្នា!", card=card("Ring up your first sale", "លក់លើកដំបូងរបស់អ្នក", "chmaba.com/guides"), hold=0.3),
            Beat("Open Point of sale.", "ចុច Point of sale។", target=menu("Point of sale"), zoom=1.25, settle=1500),
            Beat("Eating here, or taking away? Open this menu.", "ញ៉ាំនៅទីនេះ ឬខ្ចប់ទៅ? ចុចបើកម៉ឺនុយនេះ។", target=order_type, zoom=1.45),
            Beat("Pick Takeaway.", "ជ្រើសរើស Takeaway។", target=option("Takeaway"), zoom=1.45, settle=400),
            Beat("One large iced latte, please. Tap it.", "សូម Iced Latte កែវធំមួយ។ ចុចលើវា។", target=tile("Iced Latte · 20 oz")),
            Beat("With oat milk? Sure.", "យក Oat milk មែនទេ? បាន។", target=lambda page: page.locator("label", has_text="Oat milk").first, zoom=1.4, settle=300),
            Beat("Add it to the order.", "បន្ថែមទៅការបញ្ជាទិញ។", target=coach("pos-add-item"), zoom=1.4),
            Beat("And a croissant.", "ហើយនំ Croissant មួយ។", target=tile("Butter Croissant")),
            Beat("Is the order right? Then press Charge.", "ការបញ្ជាទិញត្រឹមត្រូវហើយឬនៅ? ចុច Charge។", target=coach("pos-charge"), zoom=1.35),
            Beat("Cash or QR? Open this menu to choose.", "សាច់ប្រាក់ ឬ QR? ចុចបើកម៉ឺនុយនេះដើម្បីជ្រើសរើស។", target=paid_by, zoom=1.45, settle=500),
            Beat("KHQR is right here. This customer pays cash.", "KHQR នៅទីនេះ។ អតិថិជននេះបង់សាច់ប្រាក់។", target=option("Cash"), zoom=1.45, settle=400),
            Beat("They give you ten dollars. Type ten.", "គេឲ្យអ្នក ១០ ដុល្លារ។ វាយ 10។", target=cash, typed="10", zoom=1.35, hold=0.3),
            Beat("The change is worked out for you.", "ប្រាក់អាប់ត្រូវបានគណនាឲ្យអ្នករួចហើយ។", target=lambda page: page.get_by_text("Change due", exact=True).locator("xpath=ancestor::div[2]").first, click=False, zoom=1.4),
            Beat("Complete the sale.", "ចុច Complete sale ដើម្បីបញ្ចប់ការលក់។", target=coach("pos-new-sale"), zoom=1.35, settle=1500),
            Beat("Want the receipt? Open Orders.", "ចង់បានវិក្កយបត្រ? ចុច Orders។", target=menu("Orders"), zoom=1.2, settle=1500),
            Beat("And press the eye.", "រួចចុចរូបភ្នែក។", target=button("View receipt"), zoom=1.3, settle=900, hold=0.7),
            Beat("Well done! That's a real sale.", "ល្អណាស់! អ្នកលក់បានហើយ។", card=card("You made your first sale", "អ្នកបានលក់លើកដំបូងហើយ", "chmaba.com/guides · t.me/chmabapos"), hold=0.6),
        ],
    )


SCENES = {"ring-up-your-first-sale": first_sale}
