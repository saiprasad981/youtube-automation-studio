from __future__ import annotations

import base64
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging_config import redact_secrets
from app.core.security import get_secret_store, mask_api_key
from app.models.entities import AIModel, AIProvider, AIUsage, ApplicationSetting
from app.services.ai.catalog import PROVIDER_DEFAULT_MODELS, TASK_PREFERENCES
from app.services.notifications.notifier import create_notification

logger = logging.getLogger("studio.ai.router")


class AIProviderError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int | None = None,
        retryable: bool = False,
        auth_error: bool = False,
        rate_limited: bool = False,
    ):
        super().__init__(redact_secrets(message))
        self.status_code = status_code
        self.retryable = retryable
        self.auth_error = auth_error
        self.rate_limited = rate_limited


def _get_router_policy(db: Session) -> dict[str, Any]:
    row = db.get(ApplicationSetting, "ai_router_policy")
    defaults = {
        "auto_select": True,
        "manual_model_id": None,
        "preferred_provider": None,
        "fallback_provider": None,
        "daily_spend_limit_usd": settings.ai_daily_spend_limit_usd,
        "monthly_spend_limit_usd": settings.ai_monthly_spend_limit_usd,
        "max_rpm": settings.ai_max_rpm,
        "disable_expensive_models": settings.ai_disable_expensive_models,
    }
    if row and isinstance(row.value_json, dict):
        defaults.update(row.value_json)
    return defaults


def get_spend_summary(db: Session) -> dict[str, float]:
    now = datetime.now(timezone.utc)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    daily_spend = (
        db.query(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0))
        .filter(AIUsage.created_at >= day_start)
        .scalar()
        or 0.0
    )
    monthly_spend = (
        db.query(func.coalesce(func.sum(AIUsage.estimated_cost_usd), 0.0))
        .filter(AIUsage.created_at >= month_start)
        .scalar()
        or 0.0
    )
    return {"daily_usd": float(daily_spend), "monthly_usd": float(monthly_spend)}


def register_provider(
    db: Session,
    provider: str,
    nickname: str,
    api_key: str,
    base_url: str | None = None,
    preferred_order: int = 100,
    daily_spend_limit_usd: float | None = None,
    monthly_spend_limit_usd: float | None = None,
    rpm_limit: int = 30,
    custom_models: list[dict[str, Any]] | None = None,
) -> AIProvider:
    import uuid

    provider_id = str(uuid.uuid4())
    secret_ref = f"ai_provider_{provider}_{provider_id}"
    store = get_secret_store()
    if api_key:
        store.set_secret(secret_ref, api_key.strip())

    rec = AIProvider(
        id=provider_id,
        provider=provider.lower(),
        nickname=nickname.strip(),
        secret_ref=secret_ref,
        masked_key=mask_api_key(api_key.strip()) if api_key else "(local)",
        base_url=base_url.strip() if base_url else None,
        enabled=True,
        preferred_order=preferred_order,
        daily_spend_limit_usd=daily_spend_limit_usd,
        monthly_spend_limit_usd=monthly_spend_limit_usd,
        rpm_limit=rpm_limit,
    )
    db.add(rec)
    db.flush()

    models_to_seed = custom_models or PROVIDER_DEFAULT_MODELS.get(rec.provider, [])
    for m in models_to_seed:
        db.add(
            AIModel(
                provider_id=rec.id,
                model_identifier=m["model_identifier"],
                display_name=m.get("display_name", m["model_identifier"]),
                capabilities_json=m.get("capabilities", ["text"]),
                context_window=m.get("context_window", 32768),
                input_cost_per_1m=m.get("input_cost_per_1m", 0.0),
                output_cost_per_1m=m.get("output_cost_per_1m", 0.0),
                is_expensive=m.get("is_expensive", False),
                available=True,
                rpm_limit=rpm_limit,
            )
        )
    db.commit()
    db.refresh(rec)
    return rec


def delete_provider(db: Session, provider_rec: AIProvider) -> None:
    store = get_secret_store()
    store.delete_secret(provider_rec.secret_ref)
    db.delete(provider_rec)
    db.commit()


def _classify_http_error(status_code: int, body: str) -> AIProviderError:
    safe_body = redact_secrets(body[:300])
    if status_code in (401, 403):
        return AIProviderError(
            f"Authentication/permission failure (HTTP {status_code}): {safe_body}",
            status_code=status_code,
            retryable=False,
            auth_error=True,
        )
    if status_code == 402:
        return AIProviderError(
            f"Insufficient credits or billing issue (HTTP 402): {safe_body}",
            status_code=status_code,
            retryable=False,
            auth_error=True,
        )
    if status_code == 429:
        return AIProviderError(
            f"Rate limit exceeded (HTTP 429): {safe_body}",
            status_code=429,
            retryable=True,
            rate_limited=True,
        )
    if status_code >= 500:
        return AIProviderError(
            f"Provider server error (HTTP {status_code}): {safe_body}",
            status_code=status_code,
            retryable=True,
        )
    return AIProviderError(
        f"Provider request rejected (HTTP {status_code}): {safe_body}",
        status_code=status_code,
        retryable=False,
    )


def call_provider_model(
    provider_rec: AIProvider,
    model_identifier: str,
    prompt: str,
    system_prompt: str = "",
    image_bytes_list: list[bytes] | None = None,
    timeout_seconds: float = 45.0,
) -> dict[str, Any]:
    """Execute a real completion call against the configured provider SDK/REST API."""
    store = get_secret_store()
    api_key = store.get_secret(provider_rec.secret_ref) or ""
    ptype = provider_rec.provider.lower()

    if ptype in ("gemini", "openai", "anthropic", "freellmapi") and not api_key:
        raise AIProviderError("Missing API key in secure store.", status_code=401, auth_error=True)

    start = time.perf_counter()
    try:
        if ptype == "gemini":
            base = (provider_rec.base_url or "https://generativelanguage.googleapis.com/v1beta").rstrip("/")
            url = f"{base}/models/{model_identifier}:generateContent"
            parts: list[dict[str, Any]] = [{"text": prompt}]
            for img in image_bytes_list or []:
                parts.append(
                    {
                        "inline_data": {
                            "mime_type": "image/jpeg",
                            "data": base64.b64encode(img).decode("ascii"),
                        }
                    }
                )
            payload: dict[str, Any] = {"contents": [{"role": "user", "parts": parts}]}
            if system_prompt:
                payload["system_instruction"] = {"parts": [{"text": system_prompt}]}
            resp = httpx.post(
                url,
                headers={"x-goog-api-key": api_key, "Content-Type": "application/json"},
                json=payload,
                timeout=timeout_seconds,
            )
            if resp.status_code >= 400:
                raise _classify_http_error(resp.status_code, resp.text)
            data = resp.json()
            candidates = data.get("candidates", [])
            text = ""
            if candidates:
                cparts = candidates[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in cparts)
            usage = data.get("usageMetadata", {})
            prompt_tokens = int(usage.get("promptTokenCount", 0))
            completion_tokens = int(usage.get("candidatesTokenCount", 0))

        elif ptype in ("openai", "openai_compatible", "freellmapi"):
            default_base = (
                "http://127.0.0.1:31415/v1"
                if ptype == "freellmapi"
                else ("https://api.openai.com/v1" if ptype == "openai" else "http://127.0.0.1:11434/v1")
            )
            base = (provider_rec.base_url or default_base).rstrip("/")
            url = f"{base}/chat/completions"
            messages: list[dict[str, Any]] = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            if image_bytes_list:
                content_blocks: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
                for img in image_bytes_list:
                    b64 = base64.b64encode(img).decode("ascii")
                    content_blocks.append(
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
                    )
                messages.append({"role": "user", "content": content_blocks})
            else:
                messages.append({"role": "user", "content": prompt})

            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            resp = httpx.post(
                url,
                headers=headers,
                json={"model": model_identifier, "messages": messages, "temperature": 0.4},
                timeout=timeout_seconds,
            )
            if resp.status_code >= 400:
                raise _classify_http_error(resp.status_code, resp.text)
            data = resp.json()
            text = data["choices"][0]["message"]["content"]
            usage = data.get("usage", {})
            prompt_tokens = int(usage.get("prompt_tokens", 0))
            completion_tokens = int(usage.get("completion_tokens", 0))

        elif ptype == "anthropic":
            base = (provider_rec.base_url or "https://api.anthropic.com/v1").rstrip("/")
            url = f"{base}/messages"
            content_blocks = []
            for img in image_bytes_list or []:
                content_blocks.append(
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/jpeg",
                            "data": base64.b64encode(img).decode("ascii"),
                        },
                    }
                )
            content_blocks.append({"type": "text", "text": prompt})
            body: dict[str, Any] = {
                "model": model_identifier,
                "max_tokens": 2048,
                "messages": [{"role": "user", "content": content_blocks}],
            }
            if system_prompt:
                body["system"] = system_prompt
            resp = httpx.post(
                url,
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json=body,
                timeout=timeout_seconds,
            )
            if resp.status_code >= 400:
                raise _classify_http_error(resp.status_code, resp.text)
            data = resp.json()
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            usage = data.get("usage", {})
            prompt_tokens = int(usage.get("input_tokens", 0))
            completion_tokens = int(usage.get("output_tokens", 0))

        elif ptype == "ollama":
            base = (provider_rec.base_url or "http://127.0.0.1:11434").rstrip("/")
            url = f"{base}/api/chat"
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            user_msg: dict[str, Any] = {"role": "user", "content": prompt}
            if image_bytes_list:
                user_msg["images"] = [base64.b64encode(img).decode("ascii") for img in image_bytes_list]
            messages.append(user_msg)
            resp = httpx.post(
                url,
                json={"model": model_identifier, "messages": messages, "stream": False},
                timeout=timeout_seconds,
            )
            if resp.status_code >= 400:
                raise _classify_http_error(resp.status_code, resp.text)
            data = resp.json()
            text = data.get("message", {}).get("content", "")
            prompt_tokens = int(data.get("prompt_eval_count", 0))
            completion_tokens = int(data.get("eval_count", 0))
        else:
            raise AIProviderError(f"Unsupported provider type: {ptype}", retryable=False)

    except AIProviderError:
        raise
    except (httpx.TimeoutException, httpx.ConnectError) as exc:
        raise AIProviderError(f"Network/timeout error: {exc}", retryable=True) from exc
    except Exception as exc:
        raise AIProviderError(f"Unexpected AI client error: {exc}", retryable=False) from exc

    latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
    return {
        "text": text,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "latency_ms": latency_ms,
    }


def _score_candidate(
    provider: AIProvider,
    model: AIModel,
    task_type: str,
    policy: dict[str, Any],
    require_vision: bool = False,
) -> tuple[int, float]:
    caps = set(model.capabilities_json or [])
    if require_vision and not (caps & {"vision", "video"}):
        return (-1, 0.0)

    desired_caps = TASK_PREFERENCES.get(task_type, ["text"])
    score = 100
    for idx, cap in enumerate(desired_caps):
        if cap in caps:
            score += (len(desired_caps) - idx) * 25

    pref = policy.get("preferred_provider")
    fallback = policy.get("fallback_provider")
    if pref and provider.provider == pref:
        score += 60
    elif fallback and provider.provider == fallback:
        score += 20

    # Prefer lower cost for routine tasks, higher capability for reasoning
    if task_type in ("simple_title", "bulk_metadata", "description"):
        cost_penalty = (model.input_cost_per_1m + model.output_cost_per_1m) * 2.0
        score -= int(min(cost_penalty, 40))

    score -= min(provider.preferred_order, 50)
    return (score, -(model.avg_latency_ms or 500.0))


def _check_provider_rpm(db: Session, provider: AIProvider, global_max_rpm: int) -> bool:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=1)
    recent_provider = (
        db.query(func.count(AIUsage.id))
        .filter(AIUsage.provider_id == provider.id, AIUsage.created_at >= cutoff)
        .scalar()
        or 0
    )
    if recent_provider >= min(provider.rpm_limit or 30, global_max_rpm):
        return False
    return True


def select_candidate_chain(
    db: Session,
    task_type: str,
    require_vision: bool = False,
) -> list[tuple[AIProvider, AIModel]]:
    policy = _get_router_policy(db)
    spend = get_spend_summary(db)
    if spend["daily_usd"] >= float(policy["daily_spend_limit_usd"]):
        raise AIProviderError(
            f"Daily AI spend limit (${policy['daily_spend_limit_usd']:.2f}) reached.",
            retryable=False,
        )
    if spend["monthly_usd"] >= float(policy["monthly_spend_limit_usd"]):
        raise AIProviderError(
            f"Monthly AI spend limit (${policy['monthly_spend_limit_usd']:.2f}) reached.",
            retryable=False,
        )

    now = datetime.now(timezone.utc)
    providers = (
        db.query(AIProvider)
        .filter(AIProvider.enabled.is_(True))
        .order_by(AIProvider.preferred_order.asc())
        .all()
    )

    candidates: list[tuple[tuple[int, float], AIProvider, AIModel]] = []
    manual_id = policy.get("manual_model_id") if not policy.get("auto_select", True) else None

    for prov in providers:
        if prov.rate_limit_reset_at:
            reset_at = prov.rate_limit_reset_at
            if reset_at.tzinfo is None:
                reset_at = reset_at.replace(tzinfo=timezone.utc)
            if reset_at > now:
                continue
        if not _check_provider_rpm(db, prov, int(policy.get("max_rpm", 30))):
            continue

        models = db.query(AIModel).filter(AIModel.provider_id == prov.id, AIModel.available.is_(True)).all()
        for mod in models:
            if policy.get("disable_expensive_models") and mod.is_expensive:
                continue
            if manual_id and mod.id != manual_id and mod.model_identifier != manual_id:
                continue
            scored = _score_candidate(prov, mod, task_type, policy, require_vision=require_vision)
            if scored[0] < 0:
                continue
            candidates.append((scored, prov, mod))

    candidates.sort(key=lambda item: item[0], reverse=True)
    return [(p, m) for _, p, m in candidates]


def route_and_execute(
    db: Session,
    task_type: str,
    prompt: str,
    system_prompt: str = "",
    video_id: str | None = None,
    image_bytes_list: list[bytes] | None = None,
    max_attempts_per_model: int = 2,
) -> dict[str, Any]:
    """Select best model for the task, execute with backoff, and fallback across eligible models."""
    require_vision = bool(image_bytes_list)
    chain = select_candidate_chain(db, task_type, require_vision=require_vision)
    if not chain and require_vision:
        # Graceful downgrade to text-only routing if no multimodal model is configured
        chain = select_candidate_chain(db, task_type, require_vision=False)
        image_bytes_list = None

    if not chain:
        raise AIProviderError(
            "No eligible AI provider/model available. Configure an API key in AI Model Manager.",
            retryable=False,
        )

    last_error: AIProviderError | None = None
    fallback_used = False

    for idx, (prov, mod) in enumerate(chain):
        if idx > 0:
            fallback_used = True
        for attempt in range(max_attempts_per_model):
            try:
                res = call_provider_model(
                    prov,
                    mod.model_identifier,
                    prompt=prompt,
                    system_prompt=system_prompt,
                    image_bytes_list=image_bytes_list,
                )
                cost = (
                    (res["prompt_tokens"] / 1_000_000.0) * mod.input_cost_per_1m
                    + (res["completion_tokens"] / 1_000_000.0) * mod.output_cost_per_1m
                )
                prov.last_success_at = datetime.now(timezone.utc)
                prov.last_error = None
                prov.rate_limit_reset_at = None
                mod.avg_latency_ms = res["latency_ms"]
                db.add(
                    AIUsage(
                        provider_id=prov.id,
                        model_identifier=mod.model_identifier,
                        task_type=task_type,
                        video_id=video_id,
                        prompt_tokens=res["prompt_tokens"],
                        completion_tokens=res["completion_tokens"],
                        estimated_cost_usd=round(cost, 6),
                        latency_ms=res["latency_ms"],
                        success=True,
                        fallback_used=fallback_used,
                    )
                )
                db.commit()
                return {
                    "text": res["text"],
                    "provider_id": prov.id,
                    "provider": prov.provider,
                    "provider_nickname": prov.nickname,
                    "model_identifier": mod.model_identifier,
                    "prompt_tokens": res["prompt_tokens"],
                    "completion_tokens": res["completion_tokens"],
                    "estimated_cost_usd": round(cost, 6),
                    "latency_ms": res["latency_ms"],
                    "fallback_used": fallback_used,
                }
            except AIProviderError as exc:
                last_error = exc
                prov.last_error = str(exc)
                if exc.rate_limited:
                    prov.rate_limit_reset_at = datetime.now(timezone.utc) + timedelta(seconds=60)
                if exc.auth_error:
                    create_notification(
                        db,
                        category="ai",
                        severity="error",
                        title=f"AI Key Error ({prov.nickname})",
                        message=str(exc),
                        action_url="/ai-models",
                        related_entity_type="ai_provider",
                        related_entity_id=prov.id,
                    )
                db.add(
                    AIUsage(
                        provider_id=prov.id,
                        model_identifier=mod.model_identifier,
                        task_type=task_type,
                        video_id=video_id,
                        success=False,
                        fallback_used=fallback_used,
                        error_message=str(exc),
                    )
                )
                db.commit()

                # Never retry invalid API keys or non-retryable auth errors on the same key
                if exc.auth_error or not exc.retryable:
                    break
                if attempt < max_attempts_per_model - 1:
                    time.sleep(0.5 * (2 ** attempt))

    raise last_error or AIProviderError("All candidate AI models failed.", retryable=False)


def test_provider_connection(db: Session, provider_rec: AIProvider, model_identifier: str | None = None) -> dict[str, Any]:
    target_model = model_identifier
    if not target_model:
        first_mod = db.query(AIModel).filter(AIModel.provider_id == provider_rec.id).first()
        target_model = first_mod.model_identifier if first_mod else "gpt-4o-mini"

    res = call_provider_model(
        provider_rec,
        target_model,
        prompt="Reply with exactly the single word: OK",
        system_prompt="You are a connectivity check. Reply with OK.",
        timeout_seconds=20.0,
    )
    provider_rec.last_success_at = datetime.now(timezone.utc)
    provider_rec.last_error = None
    db.commit()
    return {
        "ok": True,
        "provider": provider_rec.provider,
        "model_identifier": target_model,
        "latency_ms": res["latency_ms"],
        "reply": res["text"][:100],
    }
