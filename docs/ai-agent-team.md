# AI agent team

Five agents that prepare growth and support work in **Admin → AI team**. They
find and draft. A person approves. No agent can send a message to a merchant or
a lead.

| Agent | What it does | Schedule when on |
|---|---|---|
| Activation | Drafts a message to merchants with no paid sale, or none for 14 days | Daily from 08:00 |
| Support | Drafts a reply to chats waiting for a person | Every 15 minutes |
| Lead finder | Finds shops on OpenStreetMap and scores them | Weekly |
| Sales | Drafts first messages and follow-ups for the best leads | Daily from 08:00 |
| Manager | Posts a daily summary to the internal Telegram group | Daily from 08:00 |

Times use `TELEGRAM_DIGEST_TIMEZONE`.

## Start it

1. Check **Settings → AI writing** has a working key. Without one, activation and
   sales use fixed Khmer and English templates, and support drafts are off.
2. Open **AI team → Agents and settings**. Every agent starts off.
3. Press **Run now** on Activation and read the drafts before switching it on.
4. Run the lead finder, or use **Leads → Paste a list** for shops you know.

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

Leads come from OpenStreetMap: shops' own public business details, under the
ODbL. The page shows the required credit. `LEAD_SEARCH_URL` defaults to the
Private.coffee Overpass server, which allows commercial use. Do not point it at
`overpass-api.de`, which does not. Map coverage of phone numbers varies, so expect
to add shops from visits and Facebook too.

## Where the code lives

- `app/services/agent_team.py`: agents, schedule, limits, approval
- `app/services/sales_leads.py`: map search, scoring, import
- `app/api/agents.py`: endpoints under `/admin/agents`
- `apps/admin/src/components/AgentTeam.jsx`: the page
- Tables: `agent_actions`, `agent_runs`, `sales_leads`
- `AGENT_TEAM_WORKER_ENABLED=false` stops all schedules
