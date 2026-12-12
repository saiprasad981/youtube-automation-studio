from __future__ import annotations

import logging
import subprocess
import sys
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import ApplicationSetting, Notification

logger = logging.getLogger("studio.notifications")


def _is_desktop_enabled(db: Session) -> bool:
    setting = db.get(ApplicationSetting, "desktop_notifications_enabled")
    if setting and isinstance(setting.value_json, bool):
        return setting.value_json
    return settings.desktop_notifications_enabled


def send_windows_toast(title: str, message: str) -> bool:
    """Best-effort non-blocking Windows 11 notification via PowerShell."""
    if sys.platform != "win32":
        return False
    safe_title = title.replace("'", "''")[:120]
    safe_msg = message.replace("'", "''")[:240]
    ps_script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null; "
        "$template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02); "
        "$textNodes = $template.GetElementsByTagName('text'); "
        f"$textNodes.Item(0).AppendChild($template.CreateTextNode('{safe_title}')) | Out-Null; "
        f"$textNodes.Item(1).AppendChild($template.CreateTextNode('{safe_msg}')) | Out-Null; "
        "$toast = [Windows.UI.Notifications.ToastNotification]::new($template); "
        "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('YouTube Automation Studio').Show($toast);"
    )
    try:
        subprocess.Popen(
            ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        return True
    except Exception as exc:
        logger.debug("Desktop toast failed: %s", exc)
        return False


def create_notification(
    db: Session,
    category: str,
    title: str,
    message: str,
    severity: str = "info",
    action_url: str | None = None,
    related_entity_type: str | None = None,
    related_entity_id: str | None = None,
    trigger_desktop: bool = True,
) -> Notification:
    notif = Notification(
        category=category,
        severity=severity,
        title=title,
        message=message,
        action_url=action_url,
        related_entity_type=related_entity_type,
        related_entity_id=related_entity_id,
    )
    if trigger_desktop and _is_desktop_enabled(db) and severity in ("warning", "error", "urgent", "success"):
        notif.desktop_notified = send_windows_toast(title, message)
    db.add(notif)
    return notif
