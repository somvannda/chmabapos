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


def first_sale() -> Scene:
    return Scene(
        *COFFEE,
        prepare=clear_held,
        beats=[
            Beat("How to ring up your first sale.", "របៀបលក់លើកដំបូងរបស់អ្នក។", card=card("Ring up your first sale", "លក់លើកដំបូងរបស់អ្នក", "chmaba.com/guides"), hold=0.6),
            Beat("From the menu on the left, open Point of sale.", "នៅម៉ឺនុយខាងឆ្វេង ចុច Point of sale។", target=lambda page: page.locator("aside").get_by_role("button", name="Point of sale").first, zoom=1.25, settle=1500),
            Beat("Check the order type at the top. Takeaway is already chosen.", "ពិនិត្យប្រភេទការបញ្ជាទិញនៅខាងលើ។ Takeaway ត្រូវបានជ្រើសរើសរួចហើយ។", target=lambda page: page.locator("main").get_by_role("button", name=re.compile("^Takeaway")).first, click=False, zoom=1.25),
            Beat("Your products are here. Tap the drink and size your customer wants.", "ទំនិញរបស់អ្នកនៅទីនេះ។ ចុចលើភេសជ្ជៈ និងទំហំដែលអតិថិជនចង់បាន។", target=tile("Iced Latte · 16 oz")),
            Beat("If the drink has options, choose one. Here, oat milk.", "ប្រសិនបើមានជម្រើស សូមជ្រើសរើសមួយ។ ឧទាហរណ៍ Oat milk។", target=lambda page: page.locator("label", has_text="Oat milk").first, zoom=1.35, settle=300),
            Beat("Then press Add item.", "បន្ទាប់មក ចុច Add item។", target=coach("pos-add-item"), zoom=1.35),
            Beat("Add anything else the same way, like a croissant.", "បន្ថែមទំនិញផ្សេងទៀតតាមរបៀបដូចគ្នា ដូចជានំ Croissant។", target=tile("Butter Croissant")),
            Beat("Check the order with your customer, then press Charge.", "ពិនិត្យការបញ្ជាទិញជាមួយអតិថិជន រួចចុច Charge។", target=coach("pos-charge"), zoom=1.3),
            Beat("Type the cash you received. The change to give back appears below.", "វាយចំនួនសាច់ប្រាក់ដែលទទួលបាន។ ប្រាក់អាប់នឹងបង្ហាញនៅខាងក្រោម។", target=lambda page: page.locator('.fixed input[type="number"], .fixed input[inputmode="decimal"]').first, typed="10", zoom=1.3, hold=0.5),
            Beat("For a QR payment, choose KHQR in this menu instead of Cash.", "សម្រាប់ការទូទាត់ QR ជ្រើសរើស KHQR ក្នុងម៉ឺនុយនេះ ជំនួស Cash។", target=lambda page: page.locator(".fixed").get_by_role("button", name=re.compile("^Cash")).first, click=False, zoom=1.3),
            Beat("If they pay two ways, choose Add another tender.", "ប្រសិនបើគេបង់ពីរវិធី ជ្រើសរើស Add another tender។", target=lambda page: page.get_by_role("button", name="Add another tender").first, click=False, zoom=1.3),
            Beat("Press Complete sale, and the sale is saved.", "ចុច Complete sale រួចការលក់ត្រូវបានរក្សាទុក។", target=coach("pos-new-sale"), zoom=1.3, settle=1500),
            Beat("To see it, open Orders.", "ដើម្បីមើល សូមចុច Orders។", target=lambda page: page.locator("aside").get_by_role("button", name="Orders").first, settle=1500),
            Beat("Press the eye to view the receipt, or the printer to print it.", "ចុចរូបភ្នែកដើម្បីមើលវិក្កយបត្រ ឬរូបម៉ាស៊ីនបោះពុម្ពដើម្បីបោះពុម្ព។", target=button("View receipt"), zoom=1.25, settle=900, hold=0.4),
            Beat("That's it. You just made your first sale.", "រួចរាល់ហើយ។ អ្នកបានលក់លើកដំបូងដោយជោគជ័យ។", card=card("You made your first sale", "អ្នកបានលក់លើកដំបូងហើយ", "chmaba.com/guides · t.me/chmabapos"), hold=0.8),
        ],
    )


SCENES = {"ring-up-your-first-sale": first_sale}
