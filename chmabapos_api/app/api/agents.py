"""Platform admin endpoints for the AI agent team (see docs/ai-agent-team.md)."""
from __future__ import annotations

import hmac
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.admin import audit
from app.config import settings
from app.deps import get_current_user, get_db, get_platform_admin, require_super_admin
from app.models import AgentAction, AgentRun, Company, EmailSend, LeadMessage, SalesLead, User
from app.schemas import (
    AgentActionApproveRequest,
    AgentActionRead,
    AgentAreaRead,
    AgentKey,
    AgentRunRead,
    AgentTeamConfigRead,
    AgentTeamConfigUpdate,
    AgentTeamRead,
    ChannelPostRead,
    ChannelRead,
    GoogleKeyUpdate,
    GooglePlaceRead,
    LeadBotStateRequest,
    LeadMessageRead,
    LeadMessageRequest,
    LeadSeries,
    LeadSeriesPreviewRead,
    LeadSeriesRead,
    LeadSeriesStep,
    LeadStatus,
    PublicSalesBotRead,
    SalesBotRead,
    SalesBotUpdate,
    SalesLeadCreateRequest,
    SalesLeadImportRead,
    SalesLeadImportRequest,
    SalesLeadPageRead,
    SalesLeadRead,
    SalesLeadUpdateRequest,
    TelegramLinkRead,
)
from app.services import agent_team, channel_posts, lead_mailing, sales_bot, sales_leads, telegram_approvals
from app.services import ai as ai_service

router = APIRouter(prefix="/admin/agents", tags=["platform-agents"])
# Outside the admin area: Telegram's webhook, the website link, and merchants.
open_router = APIRouter()


def _lead_read(lead: SalesLead) -> SalesLeadRead:
    read = SalesLeadRead.model_validate(lead)
    read.in_bot = lead.telegram_chat_id is not None
    read.on_google = sales_leads.google_place_id(lead) is not None
    return read


async def _action_reads(db: AsyncSession, actions: list[AgentAction]) -> list[AgentActionRead]:
    async def by_id(model, ids: set) -> dict:
        ids.discard(None)
        if not ids:
            return {}
        return {row.id: row for row in (await db.execute(select(model).where(model.id.in_(ids)))).scalars().all()}

    companies = await by_id(Company, {action.company_id for action in actions})
    users = await by_id(User, {action.user_id for action in actions})
    leads = await by_id(SalesLead, {action.lead_id for action in actions})
    reads = []
    for action in actions:
        company, user, lead = companies.get(action.company_id), users.get(action.user_id), leads.get(action.lead_id)
        reads.append(
            AgentActionRead(
                id=action.id,
                agent=action.agent,
                kind=action.kind,
                status=action.status,
                channel=action.channel,
                title=action.title,
                body=action.body,
                reason=action.reason,
                evidence=[str(item) for item in action.evidence or []],
                source=action.source,
                company_id=action.company_id,
                company_name=company.name if company else None,
                recipient=(f"{user.full_name or user.email} <{user.email}>" if user else None),
                conversation_id=action.conversation_id,
                lead=_lead_read(lead) if lead else None,
                created_at=action.created_at,
                decided_at=action.decided_at,
                sent_at=action.sent_at,
            )
        )
    return reads


async def _bot_read(db: AsyncSession) -> SalesBotRead:
    bot = await sales_bot.load_bot(db)
    return SalesBotRead(
        connected=bool(bot.get(sales_bot.TOKEN_KEY)), enabled=sales_bot.is_on(bot), username=bot.get(sales_bot.USERNAME_KEY) or None,
        platform_bot_available=bool((settings.telegram_bot_token or "").strip()),
    )


def _decision_error(exc: Exception) -> HTTPException:
    if isinstance(exc, agent_team.ActionNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("", response_model=AgentTeamRead)
async def read_team(user: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> AgentTeamRead:
    """Settings, queue sizes and each agent's latest run."""
    config = await agent_team.load_config(db)
    try:
        await ai_service.require_chat_config(db)
        ai_ready = True
    except ai_service.AINotConfiguredError:
        ai_ready = False
    pending = dict(
        (await db.execute(select(AgentAction.agent, func.count(AgentAction.id)).where(AgentAction.status == "pending").group_by(AgentAction.agent))).all()
    )
    leads = dict((await db.execute(select(SalesLead.status, func.count(SalesLead.id)).group_by(SalesLead.status))).all())
    runs = (
        await db.execute(select(AgentRun).distinct(AgentRun.agent).order_by(AgentRun.agent, AgentRun.started_at.desc()))
    ).scalars().all()
    return AgentTeamRead(
        config=AgentTeamConfigRead.model_validate(config),
        areas=[AgentAreaRead(key=key, label=area["label"]) for key, area in sales_leads.AREAS.items()],
        ai_ready=ai_ready,
        bot=await _bot_read(db),
        group_ready=telegram_approvals.group_ready(),
        my_telegram_connected=user.telegram_chat_id is not None,
        bot_waiting=await db.scalar(select(func.count(SalesLead.id)).where(SalesLead.needs_person.is_(True))) or 0,
        google_ready=await sales_leads.google_key(db) is not None,
        worker_enabled=settings.agent_team_worker_enabled,
        pending=pending,
        ready=await db.scalar(select(func.count(AgentAction.id)).where(AgentAction.status == "ready")) or 0,
        leads=leads,
        last_runs={run.agent: AgentRunRead.model_validate(run) for run in runs},
    )


@router.patch("/config", response_model=AgentTeamConfigRead)
async def update_config(
    payload: AgentTeamConfigUpdate, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> AgentTeamConfigRead:
    changes = payload.model_dump(exclude_unset=True)
    config = await agent_team.save_config(db, changes)
    await audit(db, actor, "admin.agent_config_updated", "agent_team", None, changes)
    await db.commit()
    return AgentTeamConfigRead.model_validate(config)


@router.put("/google-key", status_code=status.HTTP_204_NO_CONTENT)
async def update_google_key(
    payload: GoogleKeyUpdate, actor: User = Depends(require_super_admin), db: AsyncSession = Depends(get_db)
) -> Response:
    """Store the Places API key, or remove it with an empty value. It is never returned."""
    await sales_leads.save_google_key(db, payload.key)
    await audit(db, actor, "admin.google_key_updated", "agent_team", None, {"set": bool(payload.key.strip())})
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{agent}/run", response_model=AgentRunRead, status_code=status.HTTP_202_ACCEPTED)
async def run_agent(
    agent: AgentKey,
    background: BackgroundTasks,
    actor: User = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentRunRead:
    """Start one agent now. Drafting takes a while, so poll ``GET /admin/agents``."""
    run = await agent_team.start_run(db, agent, "manual")
    await audit(db, actor, "admin.agent_run_started", "agent_run", run.id, {"agent": agent})
    await db.commit()
    background.add_task(agent_team.execute_run, run.id, agent)
    return AgentRunRead.model_validate(run)


@router.get("/actions", response_model=list[AgentActionRead])
async def list_actions(
    _: User = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
    action_status: str = Query(default="pending", alias="status", max_length=20),
    limit: int = Query(default=100, ge=1, le=200),
) -> list[AgentActionRead]:
    """Drafts by status. ``history`` lists everything already decided."""
    query = select(AgentAction)
    if action_status == "history":
        query = query.where(AgentAction.status.in_(["sent", "dismissed", "expired"])).order_by(AgentAction.decided_at.desc().nulls_last())
    else:
        # People waiting for an answer first, then merchants, then the best leads.
        turn = case({"support": 0, "activation": 1}, value=AgentAction.agent, else_=2)
        query = query.where(AgentAction.status == action_status).order_by(turn, AgentAction.created_at)
    return await _action_reads(db, list((await db.execute(query.limit(limit))).scalars().all()))


@router.post("/actions/{action_id}/approve", response_model=AgentActionRead)
async def approve_action(
    action_id: UUID,
    payload: AgentActionApproveRequest,
    actor: User = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> AgentActionRead:
    """Send a merchant message, or clear a lead message to be sent by hand."""
    try:
        action = await agent_team.approve(db, action_id, actor_id=actor.id, body=payload.body)
    except (agent_team.ActionNotFound, agent_team.ActionConflict) as exc:
        raise _decision_error(exc) from exc
    await audit(db, actor, "admin.agent_action_approved", "agent_action", action.id, {"kind": action.kind, "status": action.status})
    await db.commit()
    return (await _action_reads(db, [action]))[0]


@router.post("/actions/{action_id}/dismiss", response_model=AgentActionRead)
async def dismiss_action(
    action_id: UUID, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> AgentActionRead:
    try:
        action = await agent_team.dismiss(db, action_id, actor_id=actor.id)
    except (agent_team.ActionNotFound, agent_team.ActionConflict) as exc:
        raise _decision_error(exc) from exc
    await audit(db, actor, "admin.agent_action_dismissed", "agent_action", action.id, {"kind": action.kind})
    await db.commit()
    return (await _action_reads(db, [action]))[0]


@router.post("/actions/{action_id}/sent", response_model=AgentActionRead)
async def mark_action_sent(
    action_id: UUID, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> AgentActionRead:
    """Record that the admin sent an approved lead message themselves."""
    try:
        action = await agent_team.mark_sent(db, action_id)
    except (agent_team.ActionNotFound, agent_team.ActionConflict) as exc:
        raise _decision_error(exc) from exc
    await audit(db, actor, "admin.agent_action_sent", "agent_action", action.id, {"channel": action.channel})
    await db.commit()
    return (await _action_reads(db, [action]))[0]


@router.get("/leads", response_model=SalesLeadPageRead)
async def list_leads(
    _: User = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
    lead_status: LeadStatus | None = Query(default=None, alias="status"),
    vertical: str | None = Query(default=None, max_length=20),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=25, ge=1, le=100),
) -> SalesLeadPageRead:
    where = []
    if lead_status:
        where.append(SalesLead.status == lead_status)
    if vertical:
        where.append(SalesLead.vertical == vertical)
    if search and search.strip():
        needle = f"%{search.strip()}%"
        where.append(or_(SalesLead.name.ilike(needle), SalesLead.phone.ilike(needle), SalesLead.address.ilike(needle)))
    total = await db.scalar(select(func.count(SalesLead.id)).where(*where)) or 0
    rows = (
        await db.execute(
            select(SalesLead)
            .where(*where)
            .order_by(SalesLead.score.desc(), SalesLead.created_at.desc(), SalesLead.id)
            .offset((page - 1) * limit)
            .limit(limit)
        )
    ).scalars().all()
    return SalesLeadPageRead(
        items=[_lead_read(row) for row in rows], total=total, page=page, pages=max(1, -(-total // limit))
    )


@router.post("/leads", response_model=SalesLeadRead, status_code=status.HTTP_201_CREATED)
async def create_lead(
    payload: SalesLeadCreateRequest, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> SalesLeadRead:
    try:
        lead = await sales_leads.create_lead(db, payload.model_dump())
    except sales_leads.LeadConflict as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    await audit(db, actor, "admin.lead_created", "sales_lead", lead.id, {"name": lead.name})
    await db.commit()
    return _lead_read(lead)


@router.post("/leads/import", response_model=SalesLeadImportRead)
async def import_leads(
    payload: SalesLeadImportRequest, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> SalesLeadImportRead:
    try:
        result = await sales_leads.import_leads(db, payload.text)
    except sales_leads.LeadImportError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    await audit(db, actor, "admin.leads_imported", "sales_lead", None, {"created": result["created"], "skipped": result["skipped"]})
    await db.commit()
    return SalesLeadImportRead(**result)


async def _lead_or_404(db: AsyncSession, lead_id: UUID) -> SalesLead:
    lead = await db.get(SalesLead, lead_id)
    if lead is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Lead not found")
    return lead


@router.get("/leads/{lead_id}/google", response_model=GooglePlaceRead)
async def read_google_details(
    lead_id: UUID, response: Response, _: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> GooglePlaceRead:
    """Ask Google for this shop's details now. Google does not allow storing them."""
    lead = await _lead_or_404(db, lead_id)
    place_id = sales_leads.google_place_id(lead)
    if place_id is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="This shop was not found through Google Maps")
    key = await sales_leads.google_key(db)
    if key is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Add a Google Maps key in Agents and settings first")
    try:
        details = await sales_leads.google_details(key, place_id)
    except sales_leads.LeadSearchError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    response.headers["Cache-Control"] = "no-store"
    return GooglePlaceRead(**details)


@router.patch("/leads/{lead_id}", response_model=SalesLeadRead)
async def update_lead(
    lead_id: UUID,
    payload: SalesLeadUpdateRequest,
    actor: User = Depends(get_platform_admin),
    db: AsyncSession = Depends(get_db),
) -> SalesLeadRead:
    lead = await _lead_or_404(db, lead_id)
    values = payload.model_dump(exclude_unset=True)
    new_status = values.pop("status", None)
    consent = values.pop("email_consent", None)
    old_email = lead.email
    try:
        cleaned = sales_leads.clean_values(values)
    except sales_leads.LeadConflict as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    for key, value in cleaned.items():
        setattr(lead, key, value)
    if lead.email != old_email and lead.email_consent_at is not None:
        # The yes was for the old address.
        lead.email_consent_at = lead.contact_id = None
    if consent is True and lead.email_consent_at is None:
        if not lead.email or not await lead_mailing.record_consent(db, lead, email=lead.email, source="admin"):
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Add the shop's email address first")
    elif consent is False and lead.email_consent_at is not None:
        await lead_mailing.withdraw(db, lead, reason="lead_stop")
    if cleaned.keys() - {"notes"}:
        sales_leads.score_lead(lead)
    if new_status:
        await agent_team.set_lead_status(db, lead, new_status)
    await audit(db, actor, "admin.lead_updated", "sales_lead", lead.id, {"fields": sorted(payload.model_fields_set), "status": lead.status})
    await db.commit()
    return _lead_read(lead)


@router.delete("/leads/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: UUID, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> Response:
    """Forget a shop entirely. Use the ``do_not_contact`` status to keep it from being found again."""
    lead = await _lead_or_404(db, lead_id)
    await audit(db, actor, "admin.lead_deleted", "sales_lead", lead.id, {"name": lead.name})
    await db.delete(lead)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# --------------------------------------------------------------------------- Telegram bot


@router.patch("/bot", response_model=SalesBotRead)
async def update_bot(
    payload: SalesBotUpdate, actor: User = Depends(require_super_admin), db: AsyncSession = Depends(get_db)
) -> SalesBotRead:
    """Connect, remove, or switch the sales bot. The token is never returned."""
    try:
        if payload.use_platform_bot:
            await sales_bot.connect(db)
        elif payload.token is not None:
            if payload.token.strip():
                await sales_bot.connect(db, payload.token)
            else:
                await sales_bot.disconnect(db)
        if payload.enabled is not None:
            if payload.enabled and not (await sales_bot.load_bot(db)).get(sales_bot.TOKEN_KEY):
                raise sales_bot.BotError("Add the bot token first.")
            await sales_bot.set_enabled(db, payload.enabled)
    except sales_bot.BotError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    await audit(db, actor, "admin.sales_bot_updated", "agent_team", None, {"token_changed": payload.token is not None or payload.use_platform_bot, "enabled": payload.enabled})
    await db.commit()
    return await _bot_read(db)


@router.post("/telegram-link", response_model=TelegramLinkRead)
async def admin_telegram_link(user: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> TelegramLinkRead:
    """A 30-minute link that connects this admin's Telegram, for group approvals."""
    name = (await sales_bot.load_bot(db)).get(sales_bot.USERNAME_KEY)
    if not name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Connect the Telegram bot first")
    return TelegramLinkRead(url=f"https://t.me/{name}?start={sales_bot.merchant_start(user.id)}", connected=user.telegram_chat_id is not None)


@router.get("/channel", response_model=ChannelRead)
async def read_channel(_: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> ChannelRead:
    """The public channel, and whether the bot may post there."""
    try:
        await channel_posts.check(await channel_posts.bot_token(db))
    except sales_bot.BotError as exc:
        return ChannelRead(channel=settings.telegram_channel, ready=False, problem=str(exc))
    return ChannelRead(channel=settings.telegram_channel, ready=True)


@router.post("/channel/posts", response_model=ChannelPostRead, status_code=status.HTTP_201_CREATED)
async def post_to_channel(
    text: str = Form(min_length=1, max_length=4096),
    silent: bool = Form(default=True),
    video: UploadFile | None = File(default=None),
    width: int | None = Form(default=None, ge=1, le=10000),
    height: int | None = Form(default=None, ge=1, le=10000),
    duration: int | None = Form(default=None, ge=0, le=36000),
    actor: User = Depends(require_super_admin),
    db: AsyncSession = Depends(get_db),
) -> ChannelPostRead:
    """Publish one post, written by the admin, to the public channel. Anyone can read it."""
    content = await video.read(channel_posts.MAX_VIDEO + 1) if video is not None else None
    try:
        url = await channel_posts.publish(
            await channel_posts.bot_token(db), text.strip(), video=content, silent=silent, width=width, height=height, duration=duration
        )
    except channel_posts.BadPost as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except sales_bot.BotError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    await audit(db, actor, "admin.channel_post", "agent_team", None, {"url": url, "text": text.strip()[:200], "video": video is not None})
    await db.commit()
    return ChannelPostRead(url=url)


@router.get("/bot/chats", response_model=list[SalesLeadRead])
async def list_bot_chats(
    _: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db), limit: int = Query(default=100, ge=1, le=200)
) -> list[SalesLeadRead]:
    """Shops that wrote to the bot. Those waiting for a person come first."""
    rows = (
        await db.execute(
            select(SalesLead)
            .where(SalesLead.telegram_chat_id.is_not(None))
            .order_by(SalesLead.needs_person.desc(), SalesLead.last_shop_message_at.desc().nulls_last())
            .limit(limit)
        )
    ).scalars().all()
    return [_lead_read(row) for row in rows]


@router.get("/leads/{lead_id}/messages", response_model=list[LeadMessageRead])
async def list_lead_messages(
    lead_id: UUID, _: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> list[LeadMessageRead]:
    rows = (
        await db.execute(select(LeadMessage).where(LeadMessage.lead_id == lead_id).order_by(LeadMessage.created_at.desc()).limit(200))
    ).scalars().all()
    return [LeadMessageRead.model_validate(row) for row in reversed(rows)]


@router.post("/leads/{lead_id}/messages", response_model=SalesLeadRead)
async def reply_to_lead(
    lead_id: UUID, payload: LeadMessageRequest, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> SalesLeadRead:
    """Answer a shop in the bot chat. The bot then leaves the chat to people."""
    lead = await _lead_or_404(db, lead_id)
    try:
        await sales_bot.team_reply(db, lead, payload.body.strip(), actor_id=actor.id)
    except sales_bot.BotError as exc:
        await db.commit()  # keeps "blocked" when Telegram said so
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    await audit(db, actor, "admin.lead_messaged", "sales_lead", lead.id, {"channel": "telegram_bot"})
    await db.commit()
    return _lead_read(lead)


@router.post("/leads/{lead_id}/bot", response_model=SalesLeadRead)
async def set_lead_bot_state(
    lead_id: UUID, payload: LeadBotStateRequest, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> SalesLeadRead:
    """Give a chat back to the bot, or take it over."""
    lead = await _lead_or_404(db, lead_id)
    if lead.telegram_chat_id is None or lead.bot_state == "stopped":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="This shop is not talking to the bot")
    lead.bot_state, lead.needs_person = payload.state, False
    await audit(db, actor, "admin.lead_bot_state", "sales_lead", lead.id, {"state": payload.state})
    await db.commit()
    return _lead_read(lead)


# --------------------------------------------------------------------------- lead emails


async def _series_read(db: AsyncSession) -> LeadSeriesRead:
    sent, clicked = (
        await db.execute(
            select(func.count(EmailSend.id), func.count(EmailSend.clicked_at)).where(EmailSend.source == lead_mailing.SOURCE)
        )
    ).one()
    return LeadSeriesRead(
        **await lead_mailing.load_series(db),
        agreed=await db.scalar(select(func.count(SalesLead.id)).where(SalesLead.email_consent_at.is_not(None))) or 0,
        sent=sent,
        clicked=clicked,
    )


@router.get("/email-series", response_model=LeadSeriesRead)
async def read_series(_: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> LeadSeriesRead:
    return await _series_read(db)


@router.put("/email-series", response_model=LeadSeriesRead)
async def update_series(
    payload: LeadSeries, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)
) -> LeadSeriesRead:
    """Save the series. Switching it on approves its emails for shops that said yes."""
    await lead_mailing.save_series(db, payload.model_dump())
    await audit(db, actor, "admin.lead_series_updated", "agent_team", None, {"enabled": payload.enabled})
    await db.commit()
    return await _series_read(db)


@router.post("/email-series/preview", response_model=LeadSeriesPreviewRead)
async def preview_series_step(
    payload: LeadSeriesStep, _: User = Depends(get_platform_admin), vertical: str = Query(default="electronics", max_length=20)
) -> LeadSeriesPreviewRead:
    subject, html = lead_mailing.render_step(payload.model_dump(), vertical=vertical, name="Sample Shop")
    return LeadSeriesPreviewRead(subject=subject, html=html.replace("{{unsubscribe}}", "#"))


# --------------------------------------------------------------------------- outside the admin area


@open_router.post("/webhooks/telegram/sales-bot", tags=["webhooks"])
async def sales_bot_webhook(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)) -> dict:
    """Telegram updates for the sales bot, checked with the shared secret."""
    secret = (await sales_bot.load_bot(db)).get(sales_bot.SECRET_KEY) or ""
    given = request.headers.get("x-telegram-bot-api-secret-token") or ""
    if not secret or not hmac.compare_digest(secret.encode(), given.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid webhook secret")
    try:
        update = await request.json()
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid JSON payload") from exc
    if isinstance(update, dict) and isinstance(update.get("update_id"), int):
        # Answer Telegram at once; an AI reply can take longer than it waits.
        background.add_task(sales_bot.handle_update, update)
    return {"ok": True}


@open_router.get("/public/sales-bot", response_model=PublicSalesBotRead, tags=["public"])
async def public_sales_bot(response: Response, db: AsyncSession = Depends(get_db)) -> PublicSalesBotRead:
    """The bot's public username for the website, or null while it is off."""
    response.headers["Cache-Control"] = "public, max-age=60"
    return PublicSalesBotRead(username=await sales_bot.username(db))


@open_router.post("/support/telegram-link", response_model=TelegramLinkRead, tags=["support"])
async def merchant_telegram_link(user: User = Depends(get_current_user), db: AsyncSession = Depends(get_db)) -> TelegramLinkRead:
    """A short-lived link that connects this merchant's Telegram to support replies."""
    name = await sales_bot.username(db)
    return TelegramLinkRead(
        url=f"https://t.me/{name}?start={sales_bot.merchant_start(user.id)}" if name else None,
        connected=user.telegram_chat_id is not None,
    )
