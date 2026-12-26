"""Creating a workspace, for the paths that need a paid plan."""
from __future__ import annotations

import re
import time

from film import Scene, call
from steps import *  # noqa: F403

PASSWORD = "guide-video-password"


def workspace(kind: str, title: str, title_km: str, hello: str, hello_km: str, company: str, store: str, pick: str, pick_km: str, plan: str, plan_km: str, starter: bool = True, need: tuple[str, str, str] | None = None) -> Scene:
    """`need` is a box to tick, as (label, say, km); without one the video checks the currency."""
    # A verified owner answers the sign-up questions. Ends on the plan, before any payment.
    email = f"owner{time.time_ns() % 10**9}@example.com"
    registered = call("POST", "/auth/register", body={"email": email, "full_name": "Sokha Chan", "password": PASSWORD})
    call("POST", "/auth/verify-email", body={"token": registered["dev_verification_token"]})
    plan_name = "Starter" if starter else "Free"
    beats = [
        opening(hello, hello_km, title, title_km),
        fill("What's the name of your business?", "អាជីវកម្មរបស់អ្នកឈ្មោះអ្វី?", field("Company or brand name"), company),
        fill("And your first store?", "ចុះហាងដំបូង?", field("First store name"), store),
        tap("Open Business type.", "បើក Business type។", dropdown("Business type")),
        tap(pick, pick_km, lambda page: page.get_by_role("option", name=re.compile("^" + kind)).first, settle=400),
        *([] if need else [tap("Check the currency you price in. Open it.", "ពិនិត្យរូបិយប័ណ្ណ។ បើកវា។", dropdown("Default currency")),
        tap("US dollar is fine.", "US Dollar គឺល្អហើយ។", lambda page: page.get_by_role("option", name=re.compile("^USD")).first, settle=400)]),
        tap("Continue.", "ចុច Continue។", button("Continue"), zoom=1.1, settle=900),
        tap("Who sells with you? Open this.", "អ្នកណាលក់ជាមួយអ្នក? បើកវា។", dropdown("Who sells with you?")),
        tap("A small team.", "ក្រុមតូចមួយ។", lambda page: page.get_by_role("option").nth(1), settle=400),
        *([tap(need[1], need[2], lambda page: page.locator("label", has_text=need[0]).first, settle=300)] if need else []),
        tap("Continue.", "ចុច Continue។", button("Continue"), zoom=1.1, settle=1400),
        tap(plan, plan_km, lambda page: page.get_by_role("button", name=re.compile("^" + plan_name)).first, zoom=1.05, settle=500, hold=0.4),
        look(*(("Press Continue, pay once, and your workspace opens.", "ចុច Continue បង់ប្រាក់ រួចកន្លែងធ្វើការបើក។") if starter else ("Press Continue, and your workspace is ready.", "ចុច Continue នោះកន្លែងធ្វើការរួចរាល់។")), button("Continue"), zoom=1.1),
        ending("That's it. Welcome to your new shop!", "រួចរាល់ហើយ។ សូមស្វាគមន៍មកកាន់ហាងថ្មី!", "Welcome to your new shop", "សូមស្វាគមន៍មកកាន់ហាងថ្មី"),
    ]
    return Scene(email, PASSWORD, start="setup/company", beats=beats)
