"""Guides for every kind of shop."""
from __future__ import annotations

from film import Scene
from shops.coffee import invite_beats
from steps import *  # noqa: F403


def online() -> Scene:
    return Scene(*SHOP, start="settings", beats=[
        opening("Sell while you sleep. Let's open your online shop!", "លក់ពេលអ្នកគេង។ តោះបើកហាងអនឡាញ!", "Take orders online", "ទទួលការកម្ម៉ង់អនឡាញ"),
        tap("Choose Online ordering.", "ជ្រើសរើស Online ordering។", section("Online ordering"), zoom=1.2),
        look("This switch turns your page on.", "ប៊ូតុងនេះបើកទំព័ររបស់អ្នក។", box("Enable online ordering"), zoom=1.2),
        look("Want the money first? Turn this on too.", "ចង់បានលុយមុន? បើកវាផង។", box("Require payment before"), zoom=1.2),
        tap("Copy your link, and share it on Facebook.", "ចុច Copy រួចចែករំលែកលើ Facebook។", button("Copy"), zoom=1.2),
        tap("Make it pretty. Choose Store page.", "ធ្វើឲ្យស្អាត។ ជ្រើសរើស Store page។", section("Store page"), zoom=1.2),
        fill("Say who you are, in one line.", "ប្រាប់ថាអ្នកជាអ្នកណា ក្នុងមួយបន្ទាត់។", lambda page: page.locator("main input[type=text], main input:not([type])").first, "Fresh snacks, fast delivery", zoom=1.2),
        tap("Pick a colour.", "ជ្រើសរើសពណ៌។", button("Emerald"), zoom=1.2, settle=400),
        tap("Save store page.", "ចុច Save store page។", button("Save store page"), zoom=1.2, settle=1300),
        go("Orders", "Ding! An order. Open Orders.", "ឌីង! មានការកម្ម៉ង់។ ចុច Orders។"),
        tap("Sophea came to pay. More actions.", "សុភាមកបង់លុយ។ ចុច More actions។", button("More actions")),
        tap("Mark as paid.", "ចុច Mark as paid។", lambda page: page.get_by_text("Mark as paid", exact=True).last, settle=700),
        tap("Money in hand? Confirm.", "បានលុយហើយ? ចុច Mark as paid ម្តងទៀត។", inside("Mark as paid"), settle=1500, hold=0.4),
        ending("Your shop never closes now.", "ឥឡូវ ហាងរបស់អ្នកមិនបិទទេ។", "Open day and night", "បើកទាំងថ្ងៃទាំងយប់"),
    ])


def khqr() -> Scene:
    return Scene(*SHOP, start="settings", beats=[
        opening("No cash? No problem. Let's take K H Q R.", "គ្មានលុយសុទ្ធ? មិនអីទេ។ តោះទទួល KHQR។", "Get paid with KHQR", "ទទួលប្រាក់តាម KHQR"),
        tap("Choose Bank and KHQR.", "ជ្រើសរើស Bank & KHQR។", section("Bank & KHQR"), zoom=1.2),
        fill("Paste your ABA PayWay link.", "បិទភ្ជាប់តំណ ABA PayWay របស់អ្នក។", coach("khqr-link"), "https://link.payway.com.kh/ABAPAY123", zoom=1.2),
        tap("Save link. It goes to our team.", "ចុច Save link។ វាទៅដល់ក្រុមយើង។", button("Save link"), zoom=1.2, settle=1500, hold=0.3),
        look("When it is connected, try a ten cent payment here.", "ពេលភ្ជាប់រួច សាកបង់ ១០ សេននៅទីនេះ។", button("Test $0.10"), zoom=1.2, hold=0.4),
        go("Point of sale", "At the counter, open Point of sale.", "នៅបញ្ជរ ចុច Point of sale។"),
        tap("Add a drink.", "បន្ថែមភេសជ្ជៈ។", tile("Cola Can"), zoom=1.1),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Tap Cash to change how they pay.", "ចុច Cash ដើម្បីប្តូររបៀបបង់។", lambda page: window(page).get_by_role("button", name="Cash", exact=True).first),
        tap("Choose KHQR.", "ជ្រើសរើស KHQR។", lambda page: page.get_by_role("option", name=re.compile("KHQR")).first, settle=700, hold=0.4),
        look("Now the customer scans, and the sale closes itself.", "ឥឡូវ អតិថិជនស្កេន ហើយការលក់បិទដោយខ្លួនឯង។", coach("pos-new-sale"), hold=0.4),
        ending("Scan, paid, done. No change to count!", "ស្កេន បង់ រួចរាល់។ មិនបាច់រាប់លុយអាប់!", "Scan, paid, done", "ស្កេន បង់ រួចរាល់"),
    ])


def staff() -> Scene:
    return Scene(*SHOP, start="team", beats=[
        opening("Trust your team, and protect your shop. Do both.", "ទុកចិត្តក្រុម និងការពារហាង។ ធ្វើទាំងពីរ។", "Set up staff access", "កំណត់សិទ្ធិបុគ្គលិក"),
        *invite_beats("srey.neang@example.com", "Cashier", "Cashier"),
        look("She is invited. She only sees what a cashier needs.", "បានអញ្ជើញហើយ។ នាងឃើញតែអ្វីដែល Cashier ត្រូវការ។", lambda page: page.get_by_text("srey.neang@example.com").first, zoom=1.2),
        go("Settings", "Now a safety lock. Open Settings.", "ឥឡូវ សោសុវត្ថិភាព។ ចុច Settings។"),
        tap("Choose Approval policy.", "ជ្រើសរើស Approval policy។", section("Approval policy"), zoom=1.2, settle=1000),
        look("Now a big refund waits for your yes.", "ឥឡូវ ការសងប្រាក់ច្រើនត្រូវរង់ចាំការយល់ព្រមពីអ្នក។", box("Turn approval controls on"), zoom=1.2, hold=0.4),
        tap("Save the policy.", "ចុច Save policy។", button("Save policy"), zoom=1.2, settle=1300),
        go("Approvals", "Requests land here. Open Approvals.", "សំណើមកដល់ទីនេះ។ ចុច Approvals។", hold=0.8),
        ending("Your team sells. You stay in control.", "ក្រុមអ្នកលក់។ អ្នកនៅតែគ្រប់គ្រង។", "Trust, with a lock", "ទុកចិត្ត ដោយមានសោ"),
    ])


def suppliers() -> Scene:
    return Scene(*SHOP, beats=[
        opening("Shelves getting empty? Let's order more.", "ធ្នើជិតអស់? តោះបញ្ជាទិញបន្ថែម។", "Buy stock from suppliers", "ទិញស្តុកពីអ្នកផ្គត់ផ្គង់"),
        go("Suppliers"),
        tap("Add supplier.", "ចុច Add supplier។", button("Add supplier"), zoom=1.2),
        fill("Their name.", "ឈ្មោះអ្នកផ្គត់ផ្គង់។", field("Name"), "Kampot Goods"),
        fill("And a phone number.", "និងលេខទូរសព្ទ។", field("Phone"), "012 555 777"),
        tap("Save it.", "ចុច Add supplier។", inside("Add supplier"), settle=1400),
        go("Purchase orders"),
        tap("New purchase order.", "ចុច New purchase order។", button("New purchase order"), zoom=1.2),
        tap("Open Product.", "បើក Product។", dropdown("Product")),
        tap("Cola.", "ជ្រើសរើស Cola។", lambda page: page.get_by_role("option", name=re.compile("^Cola")).first, settle=400),
        tap("Open Supplier.", "បើក Supplier។", dropdown("Supplier")),
        tap("Kampot Goods.", "ជ្រើសរើស Kampot Goods។", lambda page: page.get_by_role("option", name=re.compile("^Kampot")).first, settle=400),
        fill("Forty-eight cans.", "៤៨ កំប៉ុង។", field("Quantity"), "48"),
        tap("Create it.", "ចុច Create purchase order។", inside("Create purchase order"), settle=1500),
        tap("Delivered? Press Receive stock.", "មកដល់ហើយ? ចុច Receive stock។", button("Receive stock"), zoom=1.2, settle=900),
        tap("Everything arrived? Confirm.", "មកដល់ទាំងអស់? ចុច Receive stock។", inside("Receive stock"), settle=1500, hold=0.3),
        ending("Stock is updated by itself. Shelves full again!", "ស្តុកធ្វើបច្ចុប្បន្នភាពដោយខ្លួនឯង។ ធ្នើពេញវិញ!", "Shelves full again", "ធ្នើពេញវិញ"),
    ])


SCENES = {
    "take-orders-online": online,
    "get-paid-with-khqr": khqr,
    "set-up-staff-access": staff,
    "buy-stock-from-suppliers": suppliers,
}
