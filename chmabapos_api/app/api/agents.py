"""Platform admin endpoints for the AI agent team (see docs/ai-agent-team.md)."""
from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Response, status
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.admin import audit
from app.config import settings
from app.deps import get_db, get_platform_admin
from app.models import AgentAction, AgentRun, Company, SalesLead, User
from app.schemas import (
    AgentActionApproveRequest,
    AgentActionRead,
    AgentAreaRead,
    AgentKey,
    AgentRunRead,
    AgentTeamConfigRead,
    AgentTeamConfigUpdate,
    AgentTeamRead,
    LeadStatus,
    SalesLeadCreateRequest,
    SalesLeadImportRead,
    SalesLeadImportRequest,
    SalesLeadPageRead,
    SalesLeadRead,
    SalesLeadUpdateRequest,
)
from app.services import agent_team, sales_leads
from app.services import ai as ai_service

router = APIRouter(prefix="/admin/agents", tags=["platform-agents"])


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
                lead=SalesLeadRead.model_validate(lead) if lead else None,
                created_at=action.created_at,
                decided_at=action.decided_at,
                sent_at=action.sent_at,
            )
        )
    return reads


def _decision_error(exc: Exception) -> HTTPException:
    if isinstance(exc, agent_team.ActionNotFound):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Draft not found")
    return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))


@router.get("", response_model=AgentTeamRead)
async def read_team(_: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> AgentTeamRead:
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
        items=[SalesLeadRead.model_validate(row) for row in rows], total=total, page=page, pages=max(1, -(-total // limit))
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
    return SalesLeadRead.model_validate(lead)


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
    try:
        cleaned = sales_leads.clean_values(values)
    except sales_leads.LeadConflict as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    for key, value in cleaned.items():
        setattr(lead, key, value)
    if cleaned.keys() - {"notes"}:
        sales_leads.score_lead(lead)
    if new_status:
        await agent_team.set_lead_status(db, lead, new_status)
    await audit(db, actor, "admin.lead_updated", "sales_lead", lead.id, {"fields": sorted(payload.model_fields_set), "status": lead.status})
    await db.commit()
    return SalesLeadRead.model_validate(lead)


@router.delete("/leads/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_lead(lead_id: UUID, actor: User = Depends(get_platform_admin), db: AsyncSession = Depends(get_db)) -> Response:
    """Forget a shop entirely. Use the ``do_not_contact`` status to keep it from being found again."""
    lead = await _lead_or_404(db, lead_id)
    await audit(db, actor, "admin.lead_deleted", "sales_lead", lead.id, {"name": lead.name})
    await db.delete(lead)
    await db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
