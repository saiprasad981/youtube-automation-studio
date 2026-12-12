from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_studio_auth
from app.core.security import get_secret_store, mask_api_key
from app.database.session import get_db
from app.models.entities import AIModel, AIProvider, AIUsage, ApplicationSetting, Video
from app.schemas.models import (
    AIBulkGenerateIn,
    AIGenerateIn,
    AIProviderCreateIn,
    AIProviderUpdateIn,
    AIRouterPolicyIn,
)
from app.services.ai.metadata_generator import generate_video_metadata
from app.services.ai.router import (
    AIProviderError,
    _get_router_policy,
    delete_provider,
    get_spend_summary,
    register_provider,
    test_provider_connection,
)
from app.workers.manager import supervisor

router = APIRouter(prefix="/api/ai", tags=["ai"], dependencies=[Depends(require_studio_auth)])


@router.get("/providers")
def list_providers(db: Session = Depends(get_db)):
    providers = db.query(AIProvider).order_by(AIProvider.preferred_order.asc()).all()
    models = db.query(AIModel).all()
    models_by_prov: dict[str, list[dict]] = {}
    for m in models:
        models_by_prov.setdefault(m.provider_id, []).append(
            {
                "id": m.id,
                "provider_id": m.provider_id,
                "model_identifier": m.model_identifier,
                "display_name": m.display_name,
                "capabilities": m.capabilities_json or [],
                "context_window": m.context_window,
                "input_cost_per_1m": m.input_cost_per_1m,
                "output_cost_per_1m": m.output_cost_per_1m,
                "is_expensive": m.is_expensive,
                "available": m.available,
                "avg_latency_ms": m.avg_latency_ms,
                "rpm_limit": m.rpm_limit,
            }
        )

    recent_usage = db.query(AIUsage).order_by(AIUsage.created_at.desc()).limit(30).all()
    return {
        "providers": [
            {
                "id": p.id,
                "provider": p.provider,
                "nickname": p.nickname,
                "masked_key": p.masked_key,
                "base_url": p.base_url,
                "enabled": p.enabled,
                "preferred_order": p.preferred_order,
                "daily_spend_limit_usd": p.daily_spend_limit_usd,
                "monthly_spend_limit_usd": p.monthly_spend_limit_usd,
                "rpm_limit": p.rpm_limit,
                "last_success_at": p.last_success_at,
                "last_error": p.last_error,
                "rate_limit_reset_at": p.rate_limit_reset_at,
                "models": models_by_prov.get(p.id, []),
            }
            for p in providers
        ],
        "policy": _get_router_policy(db),
        "spend": get_spend_summary(db),
        "recent_usage": [
            {
                "id": u.id,
                "model_identifier": u.model_identifier,
                "task_type": u.task_type,
                "prompt_tokens": u.prompt_tokens,
                "completion_tokens": u.completion_tokens,
                "estimated_cost_usd": u.estimated_cost_usd,
                "latency_ms": u.latency_ms,
                "success": u.success,
                "fallback_used": u.fallback_used,
                "error_message": u.error_message,
                "created_at": u.created_at,
            }
            for u in recent_usage
        ],
    }


@router.post("/providers")
def add_provider(payload: AIProviderCreateIn, db: Session = Depends(get_db)):
    rec = register_provider(
        db,
        provider=payload.provider,
        nickname=payload.nickname,
        api_key=payload.api_key,
        base_url=payload.base_url,
        preferred_order=payload.preferred_order,
        daily_spend_limit_usd=payload.daily_spend_limit_usd,
        monthly_spend_limit_usd=payload.monthly_spend_limit_usd,
        rpm_limit=payload.rpm_limit,
    )
    return {"id": rec.id, "provider": rec.provider, "nickname": rec.nickname, "masked_key": rec.masked_key}


@router.patch("/providers/{provider_id}")
def update_provider(provider_id: str, payload: AIProviderUpdateIn, db: Session = Depends(get_db)):
    p = db.get(AIProvider, provider_id)
    if not p:
        raise HTTPException(status_code=404, detail="AI provider not found.")
    if payload.nickname is not None:
        p.nickname = payload.nickname
    if payload.enabled is not None:
        p.enabled = payload.enabled
    if payload.preferred_order is not None:
        p.preferred_order = payload.preferred_order
    if payload.base_url is not None:
        p.base_url = payload.base_url
    if payload.daily_spend_limit_usd is not None:
        p.daily_spend_limit_usd = payload.daily_spend_limit_usd
    if payload.monthly_spend_limit_usd is not None:
        p.monthly_spend_limit_usd = payload.monthly_spend_limit_usd
    if payload.rpm_limit is not None:
        p.rpm_limit = payload.rpm_limit
    if payload.api_key:
        store = get_secret_store()
        store.set_secret(p.secret_ref, payload.api_key.strip())
        p.masked_key = mask_api_key(payload.api_key.strip())
        p.last_error = None
    db.commit()
    return {"ok": True}


@router.delete("/providers/{provider_id}")
def remove_provider(provider_id: str, db: Session = Depends(get_db)):
    p = db.get(AIProvider, provider_id)
    if not p:
        raise HTTPException(status_code=404, detail="AI provider not found.")
    delete_provider(db, p)
    return {"ok": True}


@router.post("/providers/{provider_id}/test")
def test_provider(provider_id: str, model_identifier: str | None = None, db: Session = Depends(get_db)):
    p = db.get(AIProvider, provider_id)
    if not p:
        raise HTTPException(status_code=404, detail="AI provider not found.")
    try:
        return test_provider_connection(db, p, model_identifier=model_identifier)
    except AIProviderError as exc:
        p.last_error = str(exc)
        db.commit()
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.put("/policy")
def update_policy(payload: AIRouterPolicyIn, db: Session = Depends(get_db)):
    row = db.get(ApplicationSetting, "ai_router_policy")
    data = payload.model_dump()
    if row:
        row.value_json = data
    else:
        db.add(ApplicationSetting(key="ai_router_policy", value_json=data))
    db.commit()
    return {"ok": True, "policy": data}


@router.post("/generate/{video_id}")
def api_generate_metadata(video_id: str, payload: AIGenerateIn, db: Session = Depends(get_db)):
    v = db.get(Video, video_id)
    if not v:
        raise HTTPException(status_code=404, detail="Video not found.")
    try:
        return generate_video_metadata(
            db,
            v,
            analyze_video_content=payload.analyze_video_content,
            writing_style=payload.writing_style,
            custom_instructions=payload.custom_instructions,
            target_field=payload.target_field,
            account_id=payload.account_id,
        )
    except AIProviderError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Metadata generation failed: {exc}") from exc


@router.post("/generate-bulk")
def api_bulk_generate(payload: AIBulkGenerateIn, db: Session = Depends(get_db)):
    queued = 0
    for vid_id in payload.video_ids:
        if db.get(Video, vid_id):
            supervisor.enqueue_metadata_generation(
                {
                    "video_id": vid_id,
                    "analyze_video_content": payload.analyze_video_content,
                    "writing_style": payload.writing_style,
                    "custom_instructions": payload.custom_instructions,
                    "account_id": payload.account_id,
                }
            )
            queued += 1
    return {"queued_count": queued}
