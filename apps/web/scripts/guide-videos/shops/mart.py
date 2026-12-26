"""Mart path."""
from __future__ import annotations

from datetime import date, timedelta

from film import Scene
from shops.coffee import close_beats
from shops.signup import workspace
from steps import *  # noqa: F403


def plan() -> Scene:
    return Scene(*MART, beats=[
        opening("Hundreds of items on the shelf? Plan first, and it's easy.", "មានទំនិញរាប់រយលើធ្នើ? រៀបចំផែនការមុន នោះងាយស្រួល។", "Plan your mart", "រៀបចំផែនការម៉ាត"),
        go("Categories", "Start with the aisles. Open Categories.", "ចាប់ផ្តើមពីជួរធ្នើ។ ចុច Categories។"),
        look("One category for each aisle. Drinks, snacks, household.", "ជួរធ្នើមួយ ប្រភេទមួយ។ ភេសជ្ជៈ អាហារសម្រន់ របស់ប្រើក្នុងផ្ទះ។", line(1), zoom=1.15, hold=0.3),
        go("Products", "Then the list. Open Products.", "បន្ទាប់ បញ្ជីទំនិញ។ ចុច Products។"),
        look("Write down the name, price, cost and barcode of each item.", "កត់ឈ្មោះ តម្លៃ ថ្លៃដើម និងបាកូដនៃទំនិញនីមួយៗ។", line(2), zoom=1.15, hold=0.4),
        look("Bananas are sold by weight. Mark those too.", "ចេកលក់តាមទម្ងន់។ កត់សម្គាល់វាផង។", line(1), zoom=1.15, hold=0.3),
        go("Inventory", "What can go bad? Open Inventory.", "អ្វីអាចខូច? ចុច Inventory។"),
        look("Milk has an expiry date. List everything like it.", "ទឹកដោះគោមានថ្ងៃផុតកំណត់។ កត់របស់ដូចនេះទាំងអស់។", lambda page: page.get_by_text("MILK-2411").first, hold=0.4),
        go("Suppliers", "And who delivers? Open Suppliers.", "អ្នកណាដឹកមក? ចុច Suppliers។"),
        look("A name and a phone number is enough.", "ឈ្មោះ និងលេខទូរសព្ទគ្រប់គ្រាន់ហើយ។", line(1), zoom=1.15),
        ending("Aisles, items, dates, suppliers. Your plan is ready.", "ជួរធ្នើ ទំនិញ ថ្ងៃផុតកំណត់ អ្នកផ្គត់ផ្គង់។ ផែនការរួចរាល់។", "Plan first, stock later", "រៀបផែនការមុន ដាក់ស្តុកក្រោយ"),
    ])


def create() -> Scene:
    return workspace("Mart", "Create your mart workspace", "បង្កើតកន្លែងធ្វើការម៉ាត", "New mart, empty shelves. Let's set it up!", "ម៉ាតថ្មី ធ្នើទទេ។ តោះរៀបចំ!",
                     "Lucky Corner Mart", "Toul Kork", "Pick Mart. The settings will fit a grocery.", "ជ្រើសរើស Mart។ ការកំណត់នឹងសមនឹងហាងលក់ទំនិញ។",
                     "Suppliers and expiry dates need Starter.", "អ្នកផ្គត់ផ្គង់ និងថ្ងៃផុតកំណត់ត្រូវការ Starter។",
                     need=("Track batches or expiry dates", "Do you sell milk or bread? Tick expiry dates.", "លក់ទឹកដោះគោ ឬនំប៉័ង? ធីកថ្ងៃផុតកំណត់។"))


def catalogue() -> Scene:
    return Scene(*MART, beats=[
        opening("Beep! That's the sound we want. Let's add an item.", "ប៊ីប! នោះជាសំឡេងដែលយើងចង់បាន។ តោះបន្ថែមទំនិញ។", "Build your mart catalogue", "បង្កើតបញ្ជីទំនិញម៉ាត"),
        go("Products"),
        tap("Add a product.", "ចុច Add product។", coach("catalog-add-product")),
        fill("Green tea.", "Green Tea។", field("Name"), "Green Tea 500ml"),
        fill("What you sell it for.", "តម្លៃលក់។", field("Price"), "1"),
        fill("And what you paid.", "និងថ្លៃដើម។", field("Cost price"), "0.55"),
        fill("Click Barcode, and scan the bottle.", "ចុច Barcode រួចស្កេនដប។", field("Barcode"), "8850123456789"),
        tap("Open Category.", "បើក Category។", dropdown("Category")),
        tap("Beverages.", "ជ្រើសរើស Beverages។", option("Beverages"), settle=400),
        fill("How many are on the shelf? Forty-eight.", "មានប៉ុន្មានលើធ្នើ? ៤៨។", field("Opening stock"), "48"),
        tap("Add it.", "ចុច Add product។", coach("product-save"), settle=1500),
        go("Point of sale", "Now test it. Open Point of sale.", "ឥឡូវ សាកវា។ ចុច Point of sale។"),
        fill("Scan it here.", "ស្កេននៅទីនេះ។", lambda page: page.get_by_placeholder("Search or scan name").first, "8850123456789", zoom=1.2, settle=1400),
        look("Found it! One scan, one item.", "រកឃើញហើយ! ស្កេនម្តង ទំនិញមួយ។", found("Green Tea"), zoom=1.2, hold=0.3),
        ending("Do your ten best sellers first. The rest can wait.", "ធ្វើទំនិញលក់ដាច់ ១០ មុន។ ដែលនៅសល់ចាំក្រោយ។", "Scan, beep, sold", "ស្កេន ប៊ីប លក់"),
    ])


def receive() -> Scene:
    return Scene(*MART, beats=[
        opening("Milk that expires is money lost. Let's track it.", "ទឹកដោះគោផុតកំណត់គឺខាតលុយ។ តោះតាមដានវា។", "Receive stock, track expiry", "ទទួលស្តុក និងតាមដានថ្ងៃផុតកំណត់"),
        go("Purchase orders", "Order first. Open Purchase orders.", "បញ្ជាទិញមុន។ ចុច Purchase orders។"),
        tap("Press New purchase order.", "ចុច New purchase order។", button("New purchase order"), zoom=1.2),
        tap("Which product? Open this.", "ទំនិញណា? បើកវា។", dropdown("Product")),
        tap("Oat milk.", "ជ្រើសរើស Oat Milk។", lambda page: page.get_by_role("option", name=re.compile("^Oat Milk")).first, settle=400),
        fill("Twenty-four boxes.", "២៤ ប្រអប់។", field("Quantity"), "24"),
        tap("Create it.", "ចុច Create purchase order។", inside("Create purchase order"), settle=1500),
        tap("The truck is here! Press Receive stock.", "ឡានមកដល់ហើយ! ចុច Receive stock។", button("Receive stock"), zoom=1.2, settle=900),
        tap("Everything arrived? Confirm.", "មកដល់ទាំងអស់? ចុច Receive stock។", inside("Receive stock"), settle=1500, hold=0.3),
        go("Products", "Now the dates. Open Products.", "ឥឡូវ ថ្ងៃផុតកំណត់។ ចុច Products។"),
        tap("Press Manage batches on the milk.", "ចុច Manage batches លើទឹកដោះគោ។", row("Oat Milk", "Manage batches"), zoom=1.2, settle=1000),
        fill("Type the batch code.", "វាយលេខកូដឡូត៍។", hint("Batch code"), "MILK-0127"),
        fill("The expiry date.", "ថ្ងៃផុតកំណត់។", lambda page: window(page).locator('input[type="date"]').last, f"{date.today() + timedelta(days=60):%m%d%Y}"),
        fill("And how many.", "និងចំនួន។", hint("Qty"), "24"),
        tap("Add batch.", "ចុច Add batch។", inside("Add batch"), settle=1400, hold=0.4),
        ending("Chmaba sells the oldest first, and warns you in time.", "Chmaba លក់ឡូត៍ចាស់មុន ហើយជូនដំណឹងទាន់ពេល។", "Oldest out first", "ចាស់ចេញមុន"),
    ])


def sell() -> Scene:
    return Scene(*MART, prepare=open_shift, start="pos", beats=[
        opening("A line of customers! Let's keep it moving.", "អតិថិជនតម្រង់ជួរ! តោះលក់ឲ្យលឿន។", "Sell and close your counter", "លក់ និងបិទបញ្ជរ"),
        tap("Scan a cola, or tap it.", "ស្កេន Coca-Cola ឬចុចវា។", tile("Coca-Cola"), zoom=1.1),
        tap("Bananas go by weight. Tap them.", "ចេកលក់តាមទម្ងន់។ ចុចវា។", tile("Bananas"), zoom=1.1),
        fill("One and a half kilos.", "មួយគីឡូកន្លះ។", lambda page: page.locator('input[type="number"][step="0.001"]').last, "1.5", zoom=1.4),
        *pay(),
        go("Orders", "A return? Open Orders.", "គេប្រគល់មកវិញ? ចុច Orders។"),
        *refund("Damaged can"),
        go("Point of sale", "End of the day. Open Point of sale.", "ចុងថ្ងៃ។ ចុច Point of sale។"),
        *close_beats("50"),
        ending("Counted and closed. See you tomorrow!", "រាប់រួច បិទរួច។ ជួបគ្នាថ្ងៃស្អែក!", "Counted and closed", "រាប់រួច បិទរួច"),
    ])


SCENES = {
    "plan-your-mart": plan,
    "create-your-mart-workspace": create,
    "build-your-mart-catalogue": catalogue,
    "receive-stock-and-track-expiry": receive,
    "sell-and-reconcile-your-mart": sell,
}
