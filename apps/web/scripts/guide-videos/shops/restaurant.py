"""Restaurant path."""
from __future__ import annotations

import re

from film import Beat, Scene
from shops.coffee import close_beats, invite_beats
from shops.signup import workspace
from steps import *  # noqa: F403


def table(name: str):
    return lambda page: page.locator("main").get_by_role("button").filter(has=page.get_by_text(name, exact=True)).first


def ticket(name: str):
    return lambda page: page.locator("main").get_by_role("button").filter(has_text=name).first


def resume(page):
    return window(page).get_by_role("button", name="Resume", exact=True).first


def plan() -> Scene:
    return Scene(*RESTAURANT, beats=[
        opening("Before you open, walk through your restaurant with me.", "មុនបើក តោះដើរមើលភោជនីយដ្ឋានជាមួយខ្ញុំ។", "Plan your restaurant", "រៀបចំផែនការភោជនីយដ្ឋាន"),
        go("Floor", "Start with the room. Open Floor.", "ចាប់ផ្តើមពីបន្ទប់។ ចុច Floor។"),
        look("Number every table, and count the chairs.", "ដាក់លេខតុ និងរាប់កៅអី។", table("T2"), hold=0.3),
        look("Group tables into areas, like a terrace.", "ចែកតុជាតំបន់ ដូចជា Terrace។", lambda page: page.get_by_text("Terrace", exact=True).first),
        go("Categories", "Next, the menu. Open Categories.", "បន្ទាប់ ម៉ឺនុយ។ ចុច Categories។"),
        look("Starters, mains, desserts, drinks. Keep it short.", "អាហារសម្រន់ មុខម្ហូបចម្បង បង្អែម ភេសជ្ជៈ។ ឲ្យខ្លី។", lambda page: page.get_by_role("row").nth(1), zoom=1.15),
        go("Kitchen", "Then the kitchen. Open Kitchen.", "បន្ទាប់ ផ្ទះបាយ។ ចុច Kitchen។"),
        look("This is what your cook will see. Use short dish names.", "នេះជាអ្វីដែលចុងភៅឃើញ។ ដាក់ឈ្មោះម្ហូបខ្លីៗ។", ticket("items"), hold=0.4),
        go("Deliveries", "Do you deliver? Open Deliveries.", "មានដឹកជញ្ជូនទេ? ចុច Deliveries។"),
        look("Each order has an address, a driver and a status.", "ការកម្ម៉ង់នីមួយៗមានអាសយដ្ឋាន អ្នកដឹក និងស្ថានភាព។", lambda page: page.get_by_role("row").nth(1), zoom=1.15, hold=0.3),
        ending("Tables, menu, kitchen. Write them down, and we'll build it.", "តុ ម៉ឺនុយ ផ្ទះបាយ។ កត់ទុក រួចយើងរៀបចំជាមួយគ្នា។", "Plan first, then build", "រៀបចំផែនការ រួចចាប់ផ្តើម"),
    ])


def create() -> Scene:
    return workspace("Restaurant", "Create your restaurant workspace", "បង្កើតកន្លែងធ្វើការភោជនីយដ្ឋាន", "Hungry guests are coming. Let's set up your restaurant!", "ភ្ញៀវកំពុងមក។ តោះរៀបចំភោជនីយដ្ឋានរបស់អ្នក!",
                     "Mekong Kitchen", "Riverside", "Pick Restaurant. You get a floor and a kitchen board.", "ជ្រើសរើស Restaurant។ អ្នកទទួលបានផែនទីតុ និងផ្ទាំងផ្ទះបាយ។",
                     "Tables and kitchen need Starter.", "តុ និងផ្ទះបាយត្រូវការ Starter។")


def menu_for_kitchen() -> Scene:
    return Scene(*RESTAURANT, beats=[
        opening("Your menu is a promise to the kitchen. Let's add a dish.", "ម៉ឺនុយជាការសន្យាចំពោះផ្ទះបាយ។ តោះបន្ថែមម្ហូប។", "A menu the kitchen can run", "ម៉ឺនុយដែលផ្ទះបាយធ្វើបាន"),
        go("Products"),
        tap("Add a product.", "ចុច Add product។", coach("catalog-add-product")),
        fill("A short name the cook can read fast.", "ឈ្មោះខ្លីដែលចុងភៅអានលឿន។", field("Name"), "Fish Amok"),
        fill("The menu price.", "តម្លៃក្នុងម៉ឺនុយ។", field("Price"), "8"),
        fill("And the cost of one plate.", "និងថ្លៃដើមមួយចាន។", field("Cost price"), "2.9"),
        tap("Open Category.", "បើក Category។", dropdown("Category")),
        tap("Main dishes.", "ជ្រើសរើស Main dishes។", option("Main dishes"), settle=400),
        tap("Cooked to order, so no stock count.", "ចម្អិនតាមការកម្ម៉ង់ មិនបាច់រាប់ស្តុក។", lambda page: page.locator("label", has_text="Track inventory").last, settle=300),
        tap("Add it.", "ចុច Add product។", coach("product-save"), settle=1500),
        tap("Rare or well done? See the beef. Press Edit product.", "ឆៅ ឬឆ្អិន? មើលសាច់គោ។ ចុច Edit product។", row("Beef Lok Lak", "Edit product"), zoom=1.2),
        look("The Doneness group asks the server every time.", "ក្រុម Doneness សួរអ្នករត់តុរាល់ដង។", dropdown("Modifier group"), hold=0.4),
        ending("Short names, clear choices. The kitchen will thank you.", "ឈ្មោះខ្លី ជម្រើសច្បាស់។ ផ្ទះបាយនឹងអរគុណអ្នក។", "Clear tickets, fast food", "បញ្ជាច្បាស់ អាហាររហ័ស"),
    ])


def tables() -> Scene:
    return Scene(*RESTAURANT, start="settings", beats=[
        opening("New tables on the balcony? Let's add them.", "មានតុថ្មីនៅយ៉រ? តោះបន្ថែម។", "Tables and QR ordering", "តុ និងការកម្ម៉ង់តាម QR"),
        tap("In Settings, choose Tables.", "ក្នុង Settings ជ្រើសរើស Tables។", section("Tables"), zoom=1.2),
        fill("First the area. Balcony.", "ដំបូង តំបន់។ Balcony។", lambda page: page.locator("main input:visible").first, "Balcony", zoom=1.2),
        tap("Add area.", "ចុច Add area។", button("Add area"), zoom=1.2, settle=900),
        fill("Now the table. T7.", "ឥឡូវ តុ។ T7។", coach("table-name"), "T7", zoom=1.2),
        tap("Add table.", "ចុច Add table។", coach("settings-tables"), zoom=1.2, settle=1000),
        tap("Want guests to order by phone? Choose Online ordering.", "ចង់ឲ្យភ្ញៀវកម្ម៉ង់តាមទូរសព្ទ? ជ្រើសរើស Online ordering។", section("Online ordering"), zoom=1.2),
        tap("Turn it on.", "បើកវា។", lambda page: page.locator("label", has_text="Enable online ordering").first, zoom=1.2, settle=1600),
        look("Every table now has its own QR code. Print them here.", "ឥឡូវ គ្រប់តុមាន QR ផ្ទាល់ខ្លួន។ បោះពុម្ពនៅទីនេះ។", lambda page: page.get_by_role("button", name=re.compile("^Print codes")).first, zoom=1.2, hold=0.4),
        go("Floor", "See the room. Open Floor.", "មើលបន្ទប់។ ចុច Floor។"),
        look("There is T7, ready for guests.", "នោះគឺ T7 រួចរាល់សម្រាប់ភ្ញៀវ។", table("T7"), hold=0.3),
        ending("Stick the code on the table, and you're done.", "បិទកូដលើតុ រួចរាល់ហើយ។", "Scan, order, eat", "ស្កេន កម្ម៉ង់ ញ៉ាំ"),
    ])


def dine_in() -> Scene:
    return Scene(*RESTAURANT, start="floor", beats=[
        opening("Two guests sit down at table three. Take their order!", "ភ្ញៀវពីរនាក់អង្គុយតុទីបី។ ទទួលការកម្ម៉ង់!", "Take a dine-in order", "ទទួលការកម្ម៉ង់នៅតុ"),
        tap("Tap T3.", "ចុច T3។", table("T3"), settle=1500),
        tap("Spring rolls to start.", "ចាប់ផ្តើមដោយ Spring Rolls។", tile("Spring Rolls"), zoom=1.1),
        tap("And grilled chicken.", "និង Grilled Chicken។", tile("Grilled Chicken"), zoom=1.1),
        tap("Send it to the kitchen. Press Hold order.", "ផ្ញើទៅផ្ទះបាយ។ ចុច Hold order។", button("Hold order"), zoom=1.4),
        tap("Hold it.", "ចុច Hold order ម្តងទៀត។", inside("Hold order"), settle=1200),
        go("Kitchen", "Did the cook get it? Open Kitchen.", "ចុងភៅទទួលបានទេ? ចុច Kitchen។"),
        look("There it is, table three.", "នៅទីនេះហើយ តុទីបី។", ticket("T3"), hold=0.4),
        go("Point of sale", "They ask for the bill. Open Point of sale.", "គេសុំគិតលុយ។ ចុច Point of sale។"),
        tap("Open Held orders.", "ចុច Held orders។", button("Held orders"), zoom=1.4),
        tap("Resume table three.", "ចុច Resume តុទីបី។", resume, settle=1200),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete the sale.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1500),
        ending("Seated, fed and paid. Next guests, please!", "អង្គុយ ញ៉ាំ និងបង់រួច។ ភ្ញៀវបន្ទាប់!", "Table three is happy", "តុទីបីពេញចិត្ត"),
    ])


def kitchen() -> Scene:
    return Scene(*RESTAURANT, start="kitchen", beats=[
        opening("You're the chef now. Let's run the kitchen!", "ឥឡូវអ្នកជាចុងភៅ។ តោះគ្រប់គ្រងផ្ទះបាយ!", "Kitchen and deliveries", "ផ្ទះបាយ និងការដឹកជញ្ជូន"),
        look("Each card is one ticket: the table, the dishes, the wait.", "កាតនីមួយៗគឺការកម្ម៉ង់មួយ៖ តុ ម្ហូប និងពេលរង់ចាំ។", ticket("T2"), hold=0.4),
        tap("Open table two.", "បើកតុទីពីរ។", ticket("T2"), settle=900),
        tap("Cook the starters first. Press Fire starters.", "ចម្អិនអាហារសម្រន់មុន។ ចុច Fire starters។", inside("Fire starters"), settle=900),
        tap("Guests are ready for more. Fire mains.", "ភ្ញៀវរួចរាល់ហើយ។ ចុច Fire mains។", inside("Fire mains"), settle=900),
        tap("On the table! Press Mark served.", "ដល់តុហើយ! ចុច Mark served។", inside("Mark served"), settle=1200),
        go("Deliveries", "Now a delivery. Open Deliveries.", "ឥឡូវ ការដឹកជញ្ជូន។ ចុច Deliveries។"),
        look("The driver is chosen already.", "បានជ្រើសរើសអ្នកដឹករួចហើយ។", lambda page: page.get_by_role("row").nth(1).get_by_text("Vibol"), hold=0.2),
        tap("It just left the shop. Press Advance.", "វាទើបចេញពីហាង។ ចុច Advance។", button("Advance"), settle=1300),
        tap("And it arrived! Press Mark delivered.", "មកដល់ហើយ! ចុច Mark delivered។", button("Mark delivered"), settle=1300, hold=0.5),
        ending("Hot food, on time. Great job, chef!", "អាហារក្តៅ ទាន់ពេល។ ល្អណាស់ ចុងភៅ!", "Hot food, on time", "អាហារក្តៅ ទាន់ពេល"),
    ])


def one_open_table(api) -> None:
    """A shift that is already open, and one unpaid table left."""
    for order in api("GET", "/held-orders") or []:
        if "T2" not in str(order.get("label")):
            api("DELETE", f"/held-orders/{order['id']}")
    if not api("GET", "/shifts/open"):
        api("POST", "/shifts/open", {"opening_float": "50"})


def close_day() -> Scene:
    return Scene(*RESTAURANT, prepare=one_open_table, start="floor", beats=[
        opening("Last guests gone? Let's close the day.", "ភ្ញៀវចុងក្រោយទៅហើយ? តោះបិទថ្ងៃ។", "Close the day", "បិទប្រចាំថ្ងៃ"),
        look("First, the floor. A busy table still has an open bill.", "ដំបូង មើលតុ។ តុដែលរវល់នៅមានវិក្កយបត្រមិនទាន់បង់។", table("T2"), hold=0.4),
        go("Point of sale", "Settle it on the register. Open Point of sale.", "គិតលុយវានៅអេក្រង់លក់។ ចុច Point of sale។"),
        tap("Held orders.", "ចុច Held orders។", button("Held orders"), zoom=1.4),
        tap("Resume the ticket.", "ចុច Resume។", resume, settle=1200),
        tap("Charge.", "ចុច Charge។", coach("pos-charge")),
        tap("Complete.", "ចុច Complete sale។", coach("pos-new-sale"), settle=1800),
        *close_beats("73.65"),
        go("Reports", "Read the day. Open Reports.", "មើលលទ្ធផល។ ចុច Reports។"),
        tap("Today.", "ជ្រើសរើស Today។", button("Today"), zoom=1.2, settle=1200),
        look("Your best dishes are right here.", "ម្ហូបលក់ដាច់ជាងគេនៅទីនេះ។", lambda page: page.get_by_text("Top products", exact=True).first, zoom=1.15, hold=0.5),
        ending("Tables clear, cash counted. Good night!", "តុទំនេរ លុយរាប់រួច។ រាត្រីសួស្តី!", "A clean close", "បិទដោយស្អាត"),
    ])


def train() -> Scene:
    return Scene(*RESTAURANT, start="team", beats=[
        opening("Opening night is near. Get your team ready.", "ថ្ងៃបើកជិតមកដល់ហើយ។ រៀបចំក្រុមរបស់អ្នក។", "Train your team and launch", "បណ្តុះបណ្តាល និងបើកហាង"),
        *invite_beats("dara@example.com", "Manager", "Manager"),
        look("Dara can see reports and approve refunds.", "ដារ៉ាអាចមើលរបាយការណ៍ និងយល់ព្រមលើការសងប្រាក់។", lambda page: page.get_by_text("dara@example.com").first, zoom=1.2),
        go("Floor", "Now rehearse. Open Floor.", "ឥឡូវ សាកល្បង។ ចុច Floor។"),
        tap("Seat a practice table. T6.", "ឲ្យអង្គុយតុសាកល្បង។ T6។", table("T6"), settle=1500),
        tap("Add an iced tea.", "បន្ថែម Iced Tea។", tile("Iced Tea"), zoom=1.1),
        tap("Hold it, so the kitchen sees it.", "ចុច Hold order ដើម្បីឲ្យផ្ទះបាយឃើញ។", button("Hold order"), zoom=1.4),
        tap("Hold order.", "ចុច Hold order។", inside("Hold order"), settle=1200),
        go("Kitchen", "Everyone, look at Kitchen.", "ទាំងអស់គ្នា មើល Kitchen។"),
        look("If the ticket is here, your team is ready.", "បើការកម្ម៉ង់នៅទីនេះ ក្រុមរបស់អ្នករួចរាល់ហើយ។", ticket("T6"), hold=0.4),
        ending("Run it three times, then open the doors.", "សាកបីដង រួចបើកហាង។", "Ready for opening night", "រួចរាល់សម្រាប់ថ្ងៃបើក"),
    ])


SCENES = {
    "plan-your-restaurant": plan,
    "create-your-restaurant-workspace": create,
    "build-a-menu-the-kitchen-can-run": menu_for_kitchen,
    "set-up-tables-and-qr-ordering": tables,
    "take-a-dine-in-order": dine_in,
    "run-the-kitchen-and-deliveries": kitchen,
    "close-the-day-and-read-reports": close_day,
    "train-your-team-and-launch": train,
}
