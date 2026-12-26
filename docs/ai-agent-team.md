# AI agent team

Five agents that prepare growth and support work in **Admin → AI team**. They
find and draft. A person approves. Two things can answer by themselves, both off by
default: support, for guide questions (see "Work 24/7"), and the Telegram bot,
for shops that write to it. The approved email series also sends on its own.

| Agent | What it does | Schedule when on |
|---|---|---|
| Activation | Drafts a message to merchants with no paid sale, or none for 14 days | Daily from 08:00 |
| Support | Drafts a reply to chats waiting for a person | Every 15 minutes |
| Lead finder | Finds shops on Google Maps | Weekly |
| Sales | Drafts first messages and follow-ups for the best leads | Daily from 08:00 |
| Manager | Posts a daily summary to the internal Telegram group | Daily from 08:00 |

Times use `TELEGRAM_DIGEST_TIMEZONE`.

## Start it

1. Check **Settings → AI writing** has a working key. Without one, activation and
   sales use fixed Khmer and English templates, and support drafts are off.
2. Open **AI team → Agents and settings**. Every agent starts off.
3. Press **Run now** on Activation and read the drafts before switching it on.
4. Paste a Google Maps key, then run the lead finder. Or use **Leads → Paste a list** for shops you know.

## Work 24/7

Each agent except the manager has a **Work 24/7** switch.

- **Support** then checks for new messages every few seconds, day and night.
- **The others** work every hour instead of once a day or week. Their daily
  limits stay the same.

Without the next setting, support still only drafts. Turn on **Answer by itself
when a help guide covers the question** to let it send. It answers as "Chmaba
assistant", never as a teammate, and the chat stays in the waiting list. These
always wait for a person:

- no help guide matches, or the assistant says it is not sure
- their plan, a charge, their account, passwords, security or a complaint
- a photo or file
- they asked for a person straight after an assistant answer
- three automatic answers in a row, or a teammate already took the chat

If a teammate is online, the agent gives them two minutes first. The cap is 200
automatic answers a day. **History** marks each one "Answered by itself". The
word filter cannot catch every sensitive question, so read History daily at first.

## What approval does

- **Support reply, merchant message:** sent at once through the normal support
  chat, with the usual bell and email.
- **Lead message:** moves to **Ready to send**. You copy it, open the chat, and
  press **I sent it**. Telegram and Facebook do not let a bot write first to
  someone who never wrote to it.

## Safeguards

- A draft expires instead of sending when its facts changed: the merchant moved
  to another stage, or wrote again in the chat. Drafts also expire after 7 days.
- Approval locks the row, so a double click sends once.
- An AI draft that quotes a price not on the plans, any percentage, or a link
  other than `https://chmaba.com` is replaced with a template. This check cannot
  catch every wrong claim, so read each draft.
- One merchant gets at most one activation draft in 14 days and three messages
  in total. Unsubscribed owners and merchants with a chat in the last 7 days are
  skipped.
- One lead gets at most three messages, four days apart. **Do not contact**
  closes its drafts and stops the lead finder from adding it again.
- The daily limit also caps the unread pile. If nobody reviews, drafting stops.

## Lead data

Leads come from Google's Places API (New). Google lets an app keep a place ID,
but not copy the shop's name, phone or address. So:

- The lead finder asks for IDs only. Google lists that search as free.
- **Show shop details** reads the name, phone and links live. They are never
  saved or sent to the AI, so sales drafts for these shops have no name in them.
  Each press is one Place Details call, which has a monthly free allowance.
- After talking to a shop, type in the name and number the owner gave you.

Do not collect listings by opening Google Maps in a script. That breaks Google's
terms. Set a daily quota on the key in Google Cloud to cap the cost. Only a super
admin can change the key.

## Post to the public channel

**AI team → Channel** publishes posts as the bot in `TELEGRAM_CHANNEL` (default
`@chmabapos`). The bot must be an admin of the channel with permission to post.

- Choose a folder. A `posts.json` in it gives the order and the words:
  `[{"text": "Coffee shop"}, {"video": "1 Coffee shop/01 plan.mp4", "text": "..."}]`.
  Without one, every MP4 becomes a post, in folder order.
- Read or change each text, then confirm. Nothing is sent before that.
- Posts already sent from this browser are skipped, so you can stop and go on later.
- Only a super admin can post, only on the live server, and only to a channel.
  Alerts, sales and customer data never use this path.

## Telegram sales bot

Telegram does not let a bot write first. A shop presses **Start** on your link or
QR code, and from then on the bot can answer and follow up.

Set it up:

1. On the live server, open **AI team → Agents and settings → Telegram sales
   bot**. Press **Use this bot** to reuse the bot in `TELEGRAM_BOT_TOKEN`, or
   paste the token of another bot. Only a super admin can do this.
   Telegram needs a public https address, so this does not work locally.
2. Switch it on, then use the links and QR codes on your website, Facebook and
   printed cards. Each has its own code, so **Bot chats** shows where a shop came
   from. The contact page shows a Telegram button by itself.

Reusing the platform bot is safe for the operations alerts and shopper sign-in:
they only send or verify, and the sales bot ignores groups. If the bot already
sends its messages to another service, connecting is refused. While connected,
`getUpdates` (used in `docs/deploy.md` to find the group's chat id) does not
work. Shoppers who write to it are pointed to the shop, not saved as leads.
The downside is shared fate: if Telegram limits the bot, alerts stop as well.

What it does:

- Answers in Khmer or English from plan data and fixed product facts. A reply
  with a price that is not on the plans, a percentage or a foreign link is
  dropped, and a person takes over.
- Hands over when a shop asks for a person, a demo, a visit or a discount, when
  it complains, sends a photo or voice message, or when the AI is not available.
  The operations group gets one alert. The bot then stays quiet until you press
  **Give back to the bot**, or the shop writes again after a day of silence.
- Joins a chat to a shop you already have, by invite link or shared phone number.
- **Stop** ends messages and emails. Only **Start** brings the bot back.

Follow-ups are still drafts. Approving one for a shop in the bot sends it at
once. If the shop wrote again in the meantime, the draft expires.

Merchants can press **Get replies on Telegram** in their support chat. They then
also receive support replies and approved activation messages there.

## Approve in the operations group

With **Approve in your Telegram group** on, each new draft is posted to the group
in `TELEGRAM_CHAT_ID` with **Approve** and **Dismiss** buttons. Lead messages that
must be sent by hand then get **I sent it**. A decision made in the admin panel,
or a draft that expires, updates the group message within seconds.

- Everyone in the group can read the drafts. Keep the group to your team.
- A button works only for a platform admin who pressed **Connect my Telegram**.
  The audit log records who decided and that it came from Telegram.
- One press sends. To change the text first, use **Edit in the admin panel**.
- Drafts over 3,300 characters can only be approved in the admin panel.
- The connected bot must be a member of the group. The platform bot already is.
- Like all group alerts, this works only with `ENVIRONMENT=production`.
- Alerts and drafts go to a private group only. The server asks Telegram what
  `TELEGRAM_CHAT_ID` is and sends nothing to a channel or to a group with a public
  @name, so the public channel `@chmabapos` cannot receive them by mistake.

## Emails to shops that agreed

A lead enters Mailing only after a recorded yes: it typed its email in the bot
after being asked, or you ticked **The shop agreed to get emails** after talking
to it. It becomes a contact in a "Leads: …" category.

The three-email series is off until you switch it on in **Agents and settings**,
and it uses the Mailing send window. It stops when the shop signs up with that
email, talks to your team, reaches Demo booked, Won or Lost, or opts out. A click
raises the lead's score and lets the sales agent follow up. Clicks need Resend's
webhook. Email replies are not read, so set the lead's status yourself.

An unsubscribe ends bot follow-ups too, and the bot cannot undo it. Activation
messages wait three days after an onboarding email.

## Where the code lives

- `app/services/agent_team.py`: agents, schedule, limits, approval
- `app/services/sales_leads.py`: Google search, scoring, import
- `app/services/channel_posts.py`: posts to the public channel
- `app/services/sales_bot.py`: Telegram bot
- `app/services/telegram_approvals.py`: approvals in the group
- `app/services/lead_mailing.py`: consent, email series, clicks
- `app/api/agents.py`: endpoints under `/admin/agents`
- `apps/admin/src/components/AgentTeam.jsx`, `AgentTeamBot.jsx`: the page
- Tables: `agent_actions`, `agent_runs`, `sales_leads`, `lead_messages`,
  `telegram_updates`
- `AGENT_TEAM_WORKER_ENABLED=false` stops all schedules
