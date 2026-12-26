"""Coffee shop path."""
from __future__ import annotations

import re
import time

from film import Beat, Scene
from steps import *  # noqa: F403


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


def plan() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("Opening a coffee shop? Prepare four things first.", "ចង់បើកហាងកាហ្វេ? រៀបចំបួនយ៉ាងជាមុនសិន។", "Plan your coffee shop", "រៀបចំផែនការហាងកាហ្វេ"),
        go("Categories", "One: your menu groups. Open Categories.", "ទីមួយ៖ ក្រុមម៉ឺនុយ។ ចុច Categories។"),
        look("Four to six groups are enough. Coffee, tea, bakery.", "៤ ទៅ ៦ ក្រុមគឺគ្រប់គ្រាន់ហើយ។ កាហ្វេ តែ នំ។", lambda page: page.get_by_role("row").filter(has_text="Bakery").first, zoom=1.15, hold=0.4),
        go("Products", "Two: price and cost. Open Products.", "ទីពីរ៖ តម្លៃលក់ និងថ្លៃដើម។ ចុច Products។"),
        tap("Look inside one drink.", "មើលភេសជ្ជៈមួយ។", row("Americano", "Edit product"), zoom=1.2),
        look("This is what the customer pays.", "នេះជាតម្លៃដែលអតិថិជនបង់។", field("Price")),
        look("And this is what one cup costs you. Write both down.", "ហើយនេះជាថ្លៃដើមមួយកែវ។ កត់ទុកទាំងពីរ។", field("Cost price"), hold=0.3),
        tap("Close it.", "ចុច Cancel ដើម្បីបិទ។", inside("Cancel"), zoom=1.1),
        go("Settings", "Three: how customers pay. Open Settings.", "ទីបី៖ របៀបបង់ប្រាក់។ ចុច Settings។"),
        tap("Choose Bank and KHQR.", "ជ្រើសរើស Bank & KHQR។", section("Bank & KHQR"), zoom=1.2),
        look("Ask ABA for your PayWay link. It goes here.", "សុំតំណ PayWay ពី ABA។ ដាក់វានៅទីនេះ។", coach("khqr-link"), zoom=1.2),
        tap("Four: your receipt. Choose Receipts.", "ទីបួន៖ វិក្កយបត្រ។ ជ្រើសរើស Receipts។", section("Receipts"), zoom=1.2),
        look("Have your logo and address ready.", "ត្រៀមឡូហ្គោ និងអាសយដ្ឋានរបស់អ្នក។", lambda page: page.get_by_text("Upload logo").first, zoom=1.2, hold=0.3),
        ending("Menu, prices, payment, receipt. Now you're ready.", "ម៉ឺនុយ តម្លៃ ការបង់ប្រាក់ វិក្កយបត្រ។ ឥឡូវអ្នករួចរាល់ហើយ។", "Now you are ready to set up", "ឥឡូវអ្នករួចរាល់ក្នុងការរៀបចំ"),
    ])


def create_workspace() -> Scene:
    code: dict[str, str] = {}
    email = f"sokha{int(time.time()) % 100000}@example.com"

    def watch(page) -> None:
        async def keep(response) -> None:
            if "/auth/register" in response.url and response.request.method == "POST":
                code["value"] = (await response.json())["dev_verification_token"]
        page.on("response", keep)

    return Scene(email, "", signed_out=True, start="signup", watch=watch, beats=[
        opening("Your shop can be online in one minute. Let's go!", "ហាងរបស់អ្នកអាចចាប់ផ្តើមក្នុងមួយនាទី។ តោះ!", "Create your workspace", "បង្កើតកន្លែងធ្វើការរបស់អ្នក"),
        fill("Type your name.", "វាយឈ្មោះរបស់អ្នក។", field("Your name"), "Sokha Chan"),
        fill("Then your email.", "បន្ទាប់មក អ៊ីមែលរបស់អ្នក។", field("Work email"), email),
        fill("Choose a password with eight characters or more.", "បង្កើតពាក្យសម្ងាត់ ៨ តួ ឬច្រើនជាង។", field("Password"), "coffee-2026"),
        tap("Continue with email.", "ចុច Continue with email។", button("Continue with email"), settle=1800),
        fill("We email you a six-digit code. Type it here.", "យើងផ្ញើលេខកូដ ៦ ខ្ទង់ទៅអ៊ីមែល។ វាយវានៅទីនេះ។", lambda page: page.locator("input:visible").first, lambda: code["value"], settle=2500, hold=0.6),
        fill("Now, what's your shop called?", "ឥឡូវ ហាងរបស់អ្នកឈ្មោះអ្វី?", field("Company or brand name"), "Sokha Coffee"),
        fill("And this branch?", "ចុះសាខានេះ?", field("First store name"), "Riverside"),
        tap("Open Business type.", "បើក Business type។", dropdown("Business type")),
        tap("Pick Café. We set up the right menu groups for you.", "ជ្រើសរើស Café។ យើងរៀបចំក្រុមម៉ឺនុយឲ្យអ្នក។", lambda page: page.get_by_role("option", name=re.compile("^Caf")).first, settle=400),
        tap("Continue.", "ចុច Continue។", button("Continue"), zoom=1.1, settle=900),
        tap("Just you, one shop? Continue again.", "មានតែអ្នក និងហាងមួយ? ចុច Continue ម្តងទៀត។", button("Continue"), zoom=1.1, settle=1200),
        tap("Start on Free. You can upgrade any time.", "ចាប់ផ្តើមជាមួយ Free។ អ្នកអាចប្តូរគម្រោងពេលណាក៏បាន។", lambda page: page.get_by_role("button", name=re.compile("^Free")).first, zoom=1.1, settle=500),
        tap("One last Continue.", "ចុច Continue ចុងក្រោយ។", button("Continue"), zoom=1.1, settle=3500, hold=0.8),
        ending("Welcome! Your shop is ready.", "សូមស្វាគមន៍! ហាងរបស់អ្នករួចរាល់ហើយ។", "Your shop is ready", "ហាងរបស់អ្នករួចរាល់ហើយ"),
    ])


def build_menu() -> Scene:
    return Scene(*COFFEE, prepare=clear_held, beats=[
        opening("Let's put a new drink on your menu.", "តោះបន្ថែមភេសជ្ជៈថ្មីក្នុងម៉ឺនុយ។", "Build your coffee menu", "បង្កើតម៉ឺនុយកាហ្វេរបស់អ្នក"),
        go("Categories", "First a group for it. Open Categories.", "ដំបូង បង្កើតក្រុម។ ចុច Categories។"),
        tap("Add a category.", "ចុច Add category។", button("Add category")),
        fill("Name it the way staff say it. Frappe.", "ដាក់ឈ្មោះដូចបុគ្គលិកហៅ។ Frappe។", field("Name"), "Frappe"),
        tap("Save it.", "រក្សាទុក។", inside("Add category")),
        go("Products", "Now the drink. Open Products.", "ឥឡូវ ភេសជ្ជៈ។ ចុច Products។"),
        tap("Add a product.", "ចុច Add product។", coach("catalog-add-product")),
        fill("What do customers call it?", "អតិថិជនហៅវាថាអ្វី?", field("Name"), "Caramel Frappe"),
        fill("The selling price.", "តម្លៃលក់។", field("Price"), "4.5"),
        fill("And what it costs you to make.", "និងថ្លៃដើម។", field("Cost price"), "1.3"),
        tap("Open Category.", "បើក Category។", dropdown("Category")),
        tap("Pick Frappe.", "ជ្រើសរើស Frappe។", option("Frappe"), settle=400),
        tap("It's made to order, so don't track stock.", "វាធ្វើតាមការកម្ម៉ង់ ដូច្នេះមិនបាច់តាមដានស្តុកទេ។", lambda page: page.locator("label", has_text="Track inventory").last, settle=300),
        tap("Add it.", "ចុច Add product។", coach("product-save"), settle=1500),
        go("Point of sale", "Is it on the register? Open Point of sale.", "មានលើអេក្រង់លក់ហើយឬនៅ? ចុច Point of sale។"),
        look("There it is, ready to sell.", "នៅទីនេះហើយ អាចលក់បាន។", tile("Caramel Frappe"), hold=0.3),
        ending("One drink done. Add the rest the same way.", "រួចមួយមុខហើយ។ បន្ថែមមុខផ្សេងតាមរបៀបដូចគ្នា។", "Your menu is growing", "ម៉ឺនុយរបស់អ្នកកំពុងរីកធំ"),
    ])


def sizes_and_extras() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("Small or large? With oat milk? Let's set that up.", "កែវតូច ឬធំ? ដាក់ Oat milk? តោះរៀបចំ។", "Sizes, milk and extras", "ទំហំ ទឹកដោះគោ និងបន្ថែម"),
        go("Products"),
        tap("Sizes first. Press Manage variants on Hot Latte.", "ទំហំជាមុន។ ចុច Manage variants លើ Hot Latte។", row("Hot Latte", "Manage variants"), zoom=1.2),
        tap("Add a variant.", "ចុច Add variant។", inside("+ Add variant")),
        fill("Call it large.", "ដាក់ឈ្មោះ Large។", lambda page: window(page).get_by_placeholder(re.compile("name", re.I)).first, "Large"),
        fill("Give this size its own price.", "ដាក់តម្លៃសម្រាប់ទំហំនេះ។", lambda page: window(page).get_by_placeholder("Price override").first, "4.75"),
        tap("Save variants.", "ចុច Save variants។", inside("Save variants"), settle=1500),
        tap("Now the milk. Open Modifier groups.", "ឥឡូវ ទឹកដោះគោ។ ចុច Modifier groups។", button("Modifier groups")),
        look("This shop already has a milk group.", "ហាងនេះមានក្រុមទឹកដោះគោរួចហើយ។", lambda page: window(page).get_by_text(re.compile("^Milk")).first),
        tap("Close it, and open the drink.", "បិទវា រួចបើកភេសជ្ជៈ។", lambda page: window(page).get_by_role("button", name="Close").first),
        tap("Press Edit product.", "ចុច Edit product។", row("Hot Latte", "Edit product"), zoom=1.2),
        tap("Open Modifier group.", "បើក Modifier group។", dropdown("Modifier group")),
        tap("Choose Milk.", "ជ្រើសរើស Milk។", option("Milk"), settle=400),
        tap("And save.", "រួចរក្សាទុក។", coach("product-save"), settle=1500),
        ending("Now the register asks for size and milk by itself.", "ឥឡូវ អេក្រង់លក់សួររកទំហំ និងទឹកដោះគោដោយស្វ័យប្រវត្តិ។", "Size is a variant, milk is a modifier", "ទំហំជា variant ទឹកដោះគោជា modifier"),
    ])


def price_for_margin() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("Busy all day, but no profit? Check your margin.", "រវល់ពេញមួយថ្ងៃ តែគ្មានចំណេញ? ពិនិត្យប្រាក់ចំណេញរបស់អ្នក។", "Price for a real margin", "កំណត់តម្លៃឲ្យមានចំណេញ"),
        go("Products"),
        tap("Open the croissant.", "បើកនំ Croissant។", row("Butter Croissant", "Edit product"), zoom=1.2),
        fill("Butter got expensive. The new cost is one fifty.", "ប៊ឺឡើងថ្លៃ។ ថ្លៃដើមថ្មីគឺ 1.50។", field("Cost price"), "1.5"),
        fill("So raise the price a little.", "ដូច្នេះ ដំឡើងតម្លៃបន្តិច។", field("Price"), "3.6"),
        tap("Save it.", "រក្សាទុក។", coach("product-save"), settle=1500),
        go("Reports", "Now see what really earns. Open Reports.", "ឥឡូវ មើលអ្វីដែលចំណេញពិត។ ចុច Reports។"),
        tap("Choose Last 7 days.", "ជ្រើសរើស Last 7 days។", button("Last 7 days"), zoom=1.2, settle=1200),
        look("Scroll to Profit margin.", "រំកិលទៅ Profit margin។", lambda page: page.get_by_text("Profit margin", exact=True).first, zoom=1.15, hold=0.5),
        look("Here is each product, with what you keep.", "នេះជាទំនិញនីមួយៗ និងប្រាក់ដែលអ្នកទទួលបាន។", lambda page: page.get_by_text("Margin by product", exact=True).first, zoom=1.15, hold=0.8),
        ending("High margin? Promote it. Low margin? Reprice it.", "ចំណេញច្រើន? ផ្សព្វផ្សាយវា។ ចំណេញតិច? កែតម្លៃ។", "Know what you keep", "ដឹងពីប្រាក់ចំណេញរបស់អ្នក"),
    ])


def payments_and_receipts() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("Get paid by QR, print a nice receipt. Ready?", "ទទួលប្រាក់តាម QR បោះពុម្ពវិក្កយបត្រស្អាត។ រួចរាល់ឬនៅ?", "Payments, receipts and display", "ការបង់ប្រាក់ វិក្កយបត្រ និងអេក្រង់"),
        go("Settings"),
        tap("Choose Bank and KHQR.", "ជ្រើសរើស Bank & KHQR។", section("Bank & KHQR"), zoom=1.2),
        fill("Paste your ABA PayWay link.", "បិទភ្ជាប់តំណ ABA PayWay របស់អ្នក។", coach("khqr-link"), "https://link.payway.com.kh/ABAPAY123", zoom=1.2),
        look("Save link sends it to us. We connect it within a day.", "Save link ផ្ញើវាមកយើង។ យើងភ្ជាប់ឲ្យក្នុងមួយថ្ងៃ។", button("Save link"), zoom=1.2),
        tap("Next, Receipts.", "បន្ទាប់ Receipts។", section("Receipts"), zoom=1.2),
        look("Upload your logo here.", "ដាក់ឡូហ្គោរបស់អ្នកនៅទីនេះ។", lambda page: page.get_by_text("Upload logo").first, zoom=1.2),
        tap("Then Customer display.", "រួច Customer display។", section("Customer display"), zoom=1.2),
        look("This turns on a second screen for your customer.", "នេះបើកអេក្រង់ទីពីរសម្រាប់អតិថិជន។", lambda page: page.locator("label", has_text="Enable the customer display").first, zoom=1.2),
        go("Point of sale", "On the register,", "នៅអេក្រង់លក់"),
        look("open the customer display with this button.", "បើកអេក្រង់អតិថិជនដោយប៊ូតុងនេះ។", button("Open customer display"), zoom=1.4, hold=0.3),
        ending("QR, receipt and second screen. All set.", "QR វិក្កយបត្រ និងអេក្រង់ទីពីរ។ រួចរាល់ហើយ។", "Checkout is ready", "ការគិតលុយរួចរាល់ហើយ"),
    ])


def holds_and_refunds() -> Scene:
    return Scene(*COFFEE, prepare=clear_held, start="pos", beats=[
        opening("Forgot the wallet? No problem. Let's hold the order.", "ភ្លេចកាបូប? មិនអីទេ។ តោះទុកការបញ្ជាទិញសិន។", "Holds and refunds", "ទុកការបញ្ជាទិញ និងសងប្រាក់វិញ"),
        tap("One americano.", "Americano មួយ។", tile("Americano"), zoom=1.1),
        tap("Press Hold order.", "ចុច Hold order។", button("Hold order"), zoom=1.4),
        fill("Write a name, so you find it again.", "សរសេរឈ្មោះ ដើម្បីងាយរក។", lambda page: window(page).locator("input").first, "Dara"),
        tap("Hold it. The next customer can order.", "ចុច Hold order។ អតិថិជនបន្ទាប់អាចកម្ម៉ង់បាន។", inside("Hold order"), settle=1000),
        tap("Dara is back! Open Held orders.", "ដារ៉ាមកវិញហើយ! ចុច Held orders។", button("Held orders"), zoom=1.4),
        tap("Resume.", "ចុច Resume។", inside("Resume"), settle=1000),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete the sale.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1500),
        go("Orders", "Wrong drink? Refund it. Open Orders.", "ខុសភេសជ្ជៈ? សងប្រាក់វិញ។ ចុច Orders។"),
        tap("Press More actions.", "ចុច More actions។", button("More actions")),
        tap("Choose Refund.", "ជ្រើសរើស Refund។", lambda page: page.get_by_text("Refund", exact=True).last),
        fill("Say why.", "សរសេរមូលហេតុ។", lambda page: window(page).locator("textarea, input[type=text], input:not([type])").last, "Wrong drink"),
        tap("And refund.", "រួចចុច Refund។", lambda page: window(page).get_by_role("button", name=re.compile(r"^Refund \$")).last, settle=1500),
        ending("Held, sold, and refunded. All on record.", "ទុក លក់ និងសងវិញ។ មានកំណត់ត្រាទាំងអស់។", "Nothing gets lost", "គ្មានអ្វីបាត់បង់ទេ"),
    ])


def keep_stock() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("The delivery is here! Let's update the stock.", "ទំនិញមកដល់ហើយ! តោះធ្វើបច្ចុប្បន្នភាពស្តុក។", "Keep your stock honest", "រក្សាស្តុកឲ្យត្រឹមត្រូវ"),
        go("Inventory"),
        tap("Press Receive stock on the croissants.", "ចុច Receive stock លើនំ Croissant។", row("Butter Croissant", "Receive stock"), zoom=1.2),
        fill("Twenty-four arrived. Type it.", "មកដល់ ២៤។ វាយលេខ។", field("Quantity to receive"), "24"),
        fill("Who brought them?", "អ្នកណាដឹកមក?", field("Supplier"), "Angkor Bakery"),
        tap("Receive.", "ចុច Receive stock។", inside("Receive stock"), settle=1500),
        tap("Dropped some? Press Adjust stock.", "ធ្លាក់ខ្លះ? ចុច Adjust stock។", row("Butter Croissant", "Adjust stock"), zoom=1.2),
        fill("Count what is left. One hundred and twenty.", "រាប់អ្វីដែលនៅសល់។ 120។", field("New quantity"), "120"),
        fill("Always say why.", "សរសេរមូលហេតុជានិច្ច។", field("Reason"), "Dropped tray"),
        tap("Save the adjustment.", "ចុច Save adjustment។", inside("Save adjustment"), settle=1500),
        tap("Who changed what? Open Stock history.", "អ្នកណាកែអ្វី? ចុច Stock history។", button("Stock history"), zoom=1.2, settle=1200),
        look("Every movement, with its reason.", "គ្រប់ចលនា ជាមួយមូលហេតុ។", lambda page: window(page).get_by_role("row").nth(1), zoom=1.2, hold=0.5),
        ending("Now the shelf and the screen agree.", "ឥឡូវ ធ្នើ និងអេក្រង់ត្រូវគ្នាហើយ។", "Shelf and screen agree", "ធ្នើ និងអេក្រង់ត្រូវគ្នា"),
    ])


def shift_beats() -> list[Beat]:
    """Open a shift, sell once, close it with a count. Used by several paths."""
    return [
        tap("Press Open shift.", "ចុច Open shift។", coach("pos-open-shift"), zoom=1.4),
        fill("Count the drawer. Fifty dollars.", "រាប់លុយក្នុងថត។ ៥០ ដុល្លារ។", coach("shift-float"), "50"),
        tap("Open it.", "ចុច Open shift។", coach("shift-confirm"), settle=1300),
    ]


def close_beats(count: str) -> list[Beat]:
    return [
        tap("Closing time. Press Close shift.", "ដល់ម៉ោងបិទ។ ចុច Close shift។", button("Close shift"), zoom=1.4, settle=1000),
        fill("Count again, and type what you have.", "រាប់ម្តងទៀត រួចវាយចំនួន។", lambda page: window(page).locator('input[type="number"]').first, count),
        tap("Close it. The difference shows at once.", "ចុចបិទ។ ភាពខុសគ្នាបង្ហាញភ្លាម។", lambda page: window(page).get_by_role("button", name=re.compile("^Close shift")).last, settle=1500, hold=1.0),
        tap("Done.", "រួចរាល់។", lambda page: window(page).get_by_role("button", name=re.compile("^(Done|Close)")).last, settle=600),
    ]


def open_and_close() -> Scene:
    return Scene(*COFFEE, prepare=clear_held, start="pos", beats=[
        opening("Good morning! Open the shop, then close it right.", "អរុណសួស្តី! បើកហាង រួចបិទឲ្យត្រឹមត្រូវ។", "Open and close the day", "បើក និងបិទហាងប្រចាំថ្ងៃ"),
        *shift_beats(),
        tap("A customer! One americano.", "អតិថិជនមកហើយ! Americano មួយ។", tile("Americano"), zoom=1.1),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1800),
        *close_beats("53.85"),
        go("Reports", "How was the day? Open Reports.", "ថ្ងៃនេះយ៉ាងណា? ចុច Reports។"),
        tap("Choose Today.", "ជ្រើសរើស Today។", button("Today"), zoom=1.2, settle=1200, hold=0.6),
        ending("Cash counted, day closed. Good night!", "រាប់លុយរួច បិទថ្ងៃរួច។ រាត្រីសួស្តី!", "The day is closed", "បិទថ្ងៃរួចរាល់"),
    ])


def invite_beats(email: str, role: str, km_role: str) -> list[Beat]:
    return [
        tap("Press Invite teammate.", "ចុច Invite teammate។", coach("team-invite"), zoom=1.2),
        fill("Type their email.", "វាយអ៊ីមែលរបស់គេ។", coach("invite-email"), email),
        tap("Open Role.", "បើក Role។", dropdown("Role")),
        tap(f"Choose {role}.", f"ជ្រើសរើស {km_role}។", option(role), settle=400),
        tap("Send the invitation.", "ចុច Send invitation។", coach("invite-send"), settle=1600),
    ]


def train_team() -> Scene:
    return Scene(*COFFEE, beats=[
        opening("A new barista starts today. Give them their own login.", "បុគ្គលិកថ្មីចាប់ផ្តើមថ្ងៃនេះ។ ផ្តល់គណនីផ្ទាល់ខ្លួនឲ្យគេ។", "Train your team", "បណ្តុះបណ្តាលក្រុមរបស់អ្នក"),
        go("Team access"),
        *invite_beats("pisey@example.com", "Cashier", "Cashier"),
        look("The invitation waits here until they accept.", "ការអញ្ជើញរង់ចាំនៅទីនេះ រហូតដល់គេយល់ព្រម។", lambda page: page.get_by_text("pisey@example.com").first, zoom=1.2, hold=0.4),
        look("What can a cashier do? See the roles below.", "តើ Cashier ធ្វើអ្វីបាន? មើលតួនាទីខាងក្រោម។", lambda page: page.get_by_text("Cashier", exact=True).last, zoom=1.2, hold=0.4),
        go("Activity", "And who did what? Open Activity.", "ហើយអ្នកណាធ្វើអ្វី? ចុច Activity។"),
        look("Every action has a name on it.", "គ្រប់សកម្មភាពមានឈ្មោះអ្នកធ្វើ។", lambda page: page.get_by_role("row").nth(1), zoom=1.2, hold=0.4),
        ending("One person, one login. That protects your till.", "មនុស្សម្នាក់ គណនីមួយ។ វាការពារប្រាក់របស់អ្នក។", "One person, one login", "មនុស្សម្នាក់ គណនីមួយ"),
    ])


def launch() -> Scene:
    return Scene(*COFFEE, prepare=clear_held, beats=[
        opening("Opening tomorrow? Run this one-minute check.", "បើកហាងស្អែក? ពិនិត្យមួយនាទីនេះសិន។", "Launch checklist", "បញ្ជីពិនិត្យមុនបើកហាង"),
        go("Products", "Check one: the menu. Open Products.", "ទីមួយ៖ ម៉ឺនុយ។ ចុច Products។"),
        look("Every item on your board should be here.", "គ្រប់មុខក្នុងម៉ឺនុយត្រូវមាននៅទីនេះ។", lambda page: page.get_by_role("row").nth(1), zoom=1.15),
        go("Point of sale", "Check two: a test sale. Open Point of sale.", "ទីពីរ៖ សាកលក់។ ចុច Point of sale។"),
        tap("Tap a drink.", "ចុចភេសជ្ជៈមួយ។", tile("Hot Latte"), zoom=1.1),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1600),
        go("Orders", "Check three: the receipt. Open Orders.", "ទីបី៖ វិក្កយបត្រ។ ចុច Orders។"),
        tap("Press the eye, and read it like a customer.", "ចុចរូបភ្នែក រួចអានដូចអតិថិជន។", button("View receipt"), settle=900, hold=0.8),
        tap("Close it.", "បិទវា។", inside("Close")),
        tap("It was only a test, so open More actions.", "វាគ្រាន់តែសាកល្បង ដូច្នេះចុច More actions។", button("More actions")),
        look("and choose Void to cancel it.", "រួចជ្រើសរើស Void ដើម្បីលុបចោល។", lambda page: page.get_by_text("Void", exact=True).last, hold=0.4),
        ending("Menu, sale, receipt. You can open the doors!", "ម៉ឺនុយ ការលក់ វិក្កយបត្រ។ អ្នកអាចបើកហាងបានហើយ!", "Open the doors", "បើកហាងបានហើយ"),
    ])


SCENES = {
    "plan-your-coffee-shop": plan,
    "create-your-workspace": create_workspace,
    "build-your-coffee-menu": build_menu,
    "sizes-milk-and-extras": sizes_and_extras,
    "price-for-margin": price_for_margin,
    "payments-receipts-and-display": payments_and_receipts,
    "ring-up-your-first-sale": first_sale,
    "holds-splits-and-refunds": holds_and_refunds,
    "keep-stock-honest": keep_stock,
    "open-and-close-the-day": open_and_close,
    "train-your-team": train_team,
    "coffee-shop-launch-checklist": launch,
}
