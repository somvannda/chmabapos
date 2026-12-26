"""Electronics path."""
from __future__ import annotations

from film import Scene
from shops.signup import workspace
from steps import *  # noqa: F403


def plan() -> Scene:
    return Scene(*ELECTRONICS, beats=[
        opening("Every phone has its own number. Your plan starts there.", "ទូរសព្ទនីមួយៗមានលេខផ្ទាល់ខ្លួន។ ផែនការចាប់ផ្តើមពីនោះ។", "Plan your electronics store", "រៀបចំផែនការហាងអេឡិចត្រូនិក"),
        go("Products", "Look at a finished shop. Open Products.", "មើលហាងដែលរៀបចំរួច។ ចុច Products។"),
        look("A phone is one product. Each unit has a serial.", "ទូរសព្ទជាទំនិញមួយ។ គ្រឿងនីមួយៗមានលេខស៊េរី។", line(1), zoom=1.15, hold=0.3),
        look("A cable is just counted. No serial needed.", "ខ្សែគ្រាន់តែរាប់។ មិនបាច់លេខស៊េរី។", lambda page: page.get_by_role("row").filter(has_text="USB-C").first, zoom=1.15, hold=0.3),
        go("Inventory", "Decide your warranty. Open Inventory.", "សម្រេចការធានា។ ចុច Inventory។"),
        tap("Press Find a serial.", "ចុច Find a serial។", button("Find a serial"), zoom=1.2, settle=1200),
        look("Each unit keeps its sale date and warranty here.", "គ្រឿងនីមួយៗរក្សាថ្ងៃលក់ និងការធានានៅទីនេះ។", lambda page: window(page).get_by_role("button", name="Service history").first, zoom=1.15, hold=0.4),
        tap("Close it.", "បិទវា។", lambda page: window(page).get_by_role("button", name="Close").first, zoom=1.15),
        go("Repairs", "Do you fix phones too? Open Repairs.", "ជួសជុលទូរសព្ទដែរ? ចុច Repairs។"),
        look("Plan who takes a device in, and who quotes the price.", "កំណត់អ្នកទទួលឧបករណ៍ និងអ្នកប្រាប់តម្លៃ។", button("New repair order"), zoom=1.2, hold=0.3),
        ending("Serials, warranty, repairs. That's your plan.", "លេខស៊េរី ការធានា ជួសជុល។ នោះជាផែនការ។", "Every unit has a story", "គ្រឿងនីមួយៗមានប្រវត្តិ"),
    ])


def create() -> Scene:
    return workspace("Electronics", "Create your electronics workspace", "បង្កើតកន្លែងធ្វើការអេឡិចត្រូនិក", "Phones, laptops, cables. Let's open your store!", "ទូរសព្ទ កុំព្យូទ័រ ខ្សែ។ តោះបើកហាង!",
                     "Volt Electronics", "Main store", "Pick Electronics.", "ជ្រើសរើស Electronics។",
                     "Serial numbers need Starter.", "លេខស៊េរីត្រូវការ Starter។",
                     need=("Track IMEI, serial numbers or warranty", "Tick I M E I and warranty. This is the important one.", "ធីក IMEI និងការធានា។ នេះសំខាន់បំផុត។"))


def catalogue() -> Scene:
    return Scene(*ELECTRONICS, beats=[
        opening("Two phones just arrived. Let's give each one its number.", "ទូរសព្ទពីរទើបមកដល់។ តោះដាក់លេខឲ្យគ្រឿងនីមួយៗ។", "A serial-tracked catalogue", "បញ្ជីទំនិញតាមលេខស៊េរី"),
        go("Products"),
        tap("Add a product.", "ចុច Add product។", coach("catalog-add-product")),
        fill("The model name.", "ឈ្មោះម៉ូដែល។", field("Name"), "Pixel 9 128GB"),
        fill("Price.", "តម្លៃលក់។", field("Price"), "699"),
        fill("Cost.", "ថ្លៃដើម។", field("Cost price"), "560"),
        tap("Turn on Track serials.", "បើក Track serials។", box("Track serials"), settle=400),
        tap("Add it.", "ចុច Add product។", coach("product-save"), settle=1600),
        tap("Now the units. Press Manage serials.", "ឥឡូវ គ្រឿងនីមួយៗ។ ចុច Manage serials។", row("Pixel 9", "Manage serials"), zoom=1.2, settle=1000),
        fill("Twelve months warranty for your customer.", "ការធានា ១២ ខែសម្រាប់អតិថិជន។", field("Customer warranty months"), "12"),
        fill("One number on each line.", "មួយលេខ មួយបន្ទាត់។", lambda page: window(page).locator("textarea").first, "PX9-A1001\nPX9-A1002"),
        tap("Add serials.", "ចុច Add serials។", inside("Add serials"), settle=1500, hold=0.5),
        ending("Two phones, two numbers, zero confusion.", "ទូរសព្ទពីរ លេខពីរ គ្មានច្រឡំ។", "One unit, one number", "មួយគ្រឿង មួយលេខ"),
    ])


def sell() -> Scene:
    return Scene(*ELECTRONICS, start="pos", beats=[
        opening("Sold! But which phone exactly? Let's do it right.", "លក់ហើយ! តែទូរសព្ទមួយណាពិតប្រាកដ? តោះធ្វើឲ្យត្រូវ។", "Sell, service, trade in", "លក់ ថែទាំ និងប្តូរយក"),
        tap("Tap the Galaxy.", "ចុច Galaxy S24។", tile("Galaxy S24"), zoom=1.1),
        tap("It asks for the serial. Tap it.", "វាសួរលេខស៊េរី។ ចុចវា។", lambda page: page.get_by_text("0/1 serials").last, zoom=1.4),
        tap("Pick the number on the box.", "ជ្រើសរើសលេខនៅលើប្រអប់។", lambda page: window(page).get_by_role("button").filter(has_text="GS24-").first, settle=500),
        tap("Confirm.", "ចុច Confirm។", inside("Confirm"), settle=700),
        *pay(),
        tap("They bring an old phone? Press Trade-in.", "គេយកទូរសព្ទចាស់មក? ចុច Trade-in។", button("Trade-in"), zoom=1.4),
        look("Type its serial and its value. That's money off the next sale.", "វាយលេខស៊េរី និងតម្លៃ។ វាបញ្ចុះលើការលក់បន្ទាប់។", field("Trade-in credit"), zoom=1.2, hold=0.4),
        tap("Close it for now.", "បិទវាសិន។", inside("Cancel")),
        go("Inventory", "Later, a question about the phone. Open Inventory.", "ពេលក្រោយ មានសំណួរអំពីទូរសព្ទ។ ចុច Inventory។"),
        tap("Find a serial.", "ចុច Find a serial។", button("Find a serial"), zoom=1.2, settle=1000),
        fill("Type the number.", "វាយលេខ។", hint("Serial or IMEI"), "GS24-7A1B2"),
        tap("Search.", "ចុច Search។", inside("Search"), settle=1300),
        look("Sold today, warranty running. All here.", "លក់ថ្ងៃនេះ ការធានាកំពុងដំណើរការ។ មានទាំងអស់។", lambda page: window(page).get_by_text("GS24-7A1B2").last, zoom=1.2, hold=0.5),
        ending("Every phone remembers its own story.", "ទូរសព្ទនីមួយៗចងចាំប្រវត្តិរបស់វា។", "Sold with its serial", "លក់ជាមួយលេខស៊េរី"),
    ])


def warranty() -> Scene:
    return Scene(*ELECTRONICS, beats=[
        opening("My screen is broken! Is it warranty, or a paid repair?", "អេក្រង់ខ្ញុំខូច! ជាការធានា ឬជួសជុលបង់លុយ?", "Warranty claims and repairs", "ការធានា និងការជួសជុល"),
        go("Products", "Under warranty? Open Products.", "នៅក្នុងការធានា? ចុច Products។"),
        tap("Press Warranty claims.", "ចុច Warranty claims។", button("Warranty claims"), zoom=1.2, settle=900),
        tap("File claim.", "ចុច File claim។", inside("File claim")),
        fill("The serial of the phone.", "លេខស៊េរីទូរសព្ទ។", field("Serial number"), "IP15-8F2K1"),
        fill("And what is wrong.", "និងបញ្ហា។", field("Issue"), "Screen flickers"),
        tap("File it.", "ចុច File claim។", inside("File claim"), settle=1400),
        tap("Agree? Press Approve.", "យល់ព្រម? ចុច Approve។", inside("Approve"), settle=1300, hold=0.4),
        tap("Close it.", "បិទវា។", lambda page: window(page).get_by_role("button", name="Close").first, zoom=1.15),
        go("Repairs", "No warranty? Open Repairs.", "គ្មានការធានា? ចុច Repairs។"),
        tap("New repair order.", "ចុច New repair order។", button("New repair order"), zoom=1.2),
        fill("The device.", "ឧបករណ៍។", field("Device"), "iPhone 12"),
        fill("The problem.", "បញ្ហា។", field("Reported issue"), "Cracked screen"),
        tap("Open the repair order.", "ចុច Open repair order។", inside("Open repair order"), settle=1600, hold=0.5),
        ending("Claim or repair, nothing gets lost on the bench.", "ធានា ឬជួសជុល គ្មានអ្វីបាត់ទេ។", "Fixed, and on record", "ជួសជុលរួច មានកំណត់ត្រា"),
    ])


SCENES = {
    "plan-your-electronics-store": plan,
    "create-your-electronics-workspace": create,
    "build-a-serial-tracked-catalogue": catalogue,
    "sell-service-and-trade-in": sell,
    "warranty-claims-and-paid-repairs": warranty,
}
