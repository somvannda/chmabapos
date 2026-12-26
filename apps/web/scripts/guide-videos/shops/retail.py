"""General retail path."""
from __future__ import annotations

from film import Scene
from shops.coffee import close_beats
from shops.signup import workspace
from steps import *  # noqa: F403


def plan() -> Scene:
    return Scene(*RETAIL, beats=[
        opening("Great shops look simple. Let's plan yours.", "ហាងល្អមើលទៅសាមញ្ញ។ តោះរៀបចំហាងរបស់អ្នក។", "Plan your retail shop", "រៀបចំផែនការហាងលក់រាយ"),
        go("Categories", "First, your sections. Open Categories.", "ដំបូង ផ្នែកនៃហាង។ ចុច Categories។"),
        look("Walk around the shop. Each corner is a category.", "ដើរជុំវិញហាង។ ជ្រុងនីមួយៗជាប្រភេទមួយ។", line(1), zoom=1.15, hold=0.3),
        go("Products", "Next, the items. Open Products.", "បន្ទាប់ ទំនិញ។ ចុច Products។"),
        look("For each one, note the price and the cost.", "សម្រាប់ទំនិញនីមួយៗ កត់តម្លៃ និងថ្លៃដើម។", line(1), zoom=1.15, hold=0.3),
        look("A T-shirt in three sizes is one product, not three.", "អាវយឺតបីទំហំជាទំនិញមួយ មិនមែនបីទេ។", lambda page: page.get_by_role("row").filter(has_text="T-Shirt").first, zoom=1.15, hold=0.4),
        go("Inventory", "How much is enough? Open Inventory.", "ប៉ុន្មានទើបគ្រប់? ចុច Inventory។"),
        look("Choose a reorder point. That's your alarm.", "កំណត់ចំណុចបញ្ជាទិញឡើងវិញ។ វាជាសំឡេងរោទិ៍របស់អ្នក។", line(1), zoom=1.15, hold=0.3),
        go("Team access", "Who will sell? Open Team access.", "អ្នកណាលក់? ចុច Team access។"),
        look("Give every person their own login.", "ផ្តល់គណនីផ្ទាល់ខ្លួនឲ្យម្នាក់ៗ។", coach("team-invite"), zoom=1.2),
        ending("Sections, items, people. Your shop is on paper.", "ផ្នែក ទំនិញ មនុស្ស។ ហាងរបស់អ្នកមានលើក្រដាសហើយ។", "Simple shops sell more", "ហាងសាមញ្ញលក់បានច្រើន"),
    ])


def create() -> Scene:
    return workspace("General retail", "Create your retail workspace", "បង្កើតកន្លែងធ្វើការហាងលក់រាយ", "Your own shop, online in one minute. Ready?", "ហាងផ្ទាល់ខ្លួន រួចរាល់ក្នុងមួយនាទី។ រួចរាល់ឬនៅ?",
                     "Lotus Gifts", "Street 240", "Pick General retail shop.", "ជ្រើសរើស General retail shop។",
                     "One counter? Free is enough to start.", "មានបញ្ជរមួយ? Free គ្រប់គ្រាន់ដើម្បីចាប់ផ្តើម។", starter=False)


def catalogue() -> Scene:
    price = lambda page: window(page).get_by_placeholder("Price override").last
    return Scene(*RETAIL, beats=[
        opening("A new bag, two colours. Let's put it on the shelf.", "កាបូបថ្មី ពីរពណ៌។ តោះដាក់លើធ្នើ។", "Build your retail catalogue", "បង្កើតបញ្ជីទំនិញហាងលក់រាយ"),
        go("Products"),
        tap("Add a product.", "ចុច Add product។", coach("catalog-add-product")),
        fill("Name it.", "ដាក់ឈ្មោះ។", field("Name"), "Weekend Bag"),
        fill("Price.", "តម្លៃលក់។", field("Price"), "28"),
        fill("Cost.", "ថ្លៃដើម។", field("Cost price"), "13"),
        tap("Open Category.", "បើក Category។", dropdown("Category")),
        tap("Apparel.", "ជ្រើសរើស Apparel។", option("Apparel"), settle=400),
        tap("Add it.", "ចុច Add product។", coach("product-save"), settle=1600),
        tap("Now the colours. Press Manage variants.", "ឥឡូវ ពណ៌។ ចុច Manage variants។", row("Weekend Bag", "Manage variants"), zoom=1.2, settle=900),
        tap("Add a variant.", "ចុច Add variant។", inside("+ Add variant")),
        fill("Black.", "Black។", lambda page: window(page).get_by_placeholder(re.compile("^Name")).last, "Black"),
        fill("Ten in stock.", "មាន ១០ ក្នុងស្តុក។", hint("Opening stock"), "10"),
        tap("Save variants.", "ចុច Save variants។", inside("Save variants"), settle=1500),
        ending("Add the next colour the same way. Easy!", "បន្ថែមពណ៌បន្ទាប់ដូចគ្នា។ ងាយណាស់!", "One bag, many colours", "កាបូបមួយ ពណ៌ច្រើន"),
    ])


def sell() -> Scene:
    return Scene(*RETAIL, prepare=open_shift, start="pos", beats=[
        opening("From first sale to closing time, in one minute.", "ពីការលក់ដំបូង ដល់ពេលបិទ ក្នុងមួយនាទី។", "Sell and close your shop", "លក់ និងបិទហាង"),
        fill("Search for candle.", "ស្វែងរក candle។", lambda page: page.get_by_placeholder("Search or scan name").first, "candle", zoom=1.2, settle=1200),
        tap("Tap it.", "ចុចវា។", found("Soy Candle"), zoom=1.2),
        *pay(),
        go("Orders", "They changed their mind? Open Orders.", "គេប្តូរចិត្ត? ចុច Orders។"),
        *refund("Changed mind"),
        go("Point of sale", "Time to go home. Open Point of sale.", "ដល់ពេលទៅផ្ទះ។ ចុច Point of sale។"),
        *close_beats("50"),
        go("Reports", "And the day? Open Reports.", "ថ្ងៃនេះយ៉ាងណា? ចុច Reports។"),
        tap("Today.", "ជ្រើសរើស Today។", button("Today"), zoom=1.2, settle=1200, hold=0.4),
        ending("Lights off. Your shop is closed, and correct.", "បិទភ្លើង។ ហាងបិទហើយ ហើយត្រឹមត្រូវ។", "Closed, and correct", "បិទហើយ ត្រឹមត្រូវ"),
    ])


SCENES = {
    "plan-your-retail-shop": plan,
    "create-your-retail-workspace": create,
    "build-your-retail-catalogue": catalogue,
    "sell-and-close-your-retail-shop": sell,
}
