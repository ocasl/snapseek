from __future__ import annotations

import base64
import hashlib
import hmac
import json
import platform
import re
import uuid
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from . import config

LICENSE_FILE = config.DATA_DIR / "license.json"
USAGE_FILE = config.DATA_DIR / "usage.json"
FREE_BATCH_LIMIT = 10
FREE_DAILY_IMAGE_SEARCH_LIMIT = 3
LICENSE_PREFIX = "SS1"
DEFAULT_LICENSE_SECRET = b"snapseek-offline-license-v1-2026"


@dataclass
class UsageStatus:
    used: int
    limit: int | None
    remaining: int | None
    date: str


@dataclass
class LicenseStatus:
    active: bool
    plan: str = "免费版"
    licensed_to: str = ""
    expires_at: str = ""
    device_id: str = ""
    reason: str = ""

    @property
    def is_member(self) -> bool:
        return self.active

    @property
    def batch_limit(self) -> int | None:
        if self.active:
            return None
        return FREE_BATCH_LIMIT

    @property
    def image_search_daily_limit(self) -> int | None:
        if self.active:
            return None
        return FREE_DAILY_IMAGE_SEARCH_LIMIT

    def display_text(self) -> str:
        if self.active:
            target = f" / {self.licensed_to}" if self.licensed_to else ""
            return f"{self.plan}{target} / 到期 {self.expires_at}"
        if self.reason:
            return f"免费版 / {self.reason}"
        return f"免费版 / 搜图每日 {FREE_DAILY_IMAGE_SEARCH_LIMIT} 次 / 批量每次 {FREE_BATCH_LIMIT} 张"


class LicenseError(ValueError):
    pass


class LicenseManager:
    def __init__(self, license_file: Path | None = None, usage_file: Path | None = None):
        self.license_file = license_file or LICENSE_FILE
        self.usage_file = usage_file or USAGE_FILE

    def device_id(self) -> str:
        return current_device_id()

    def status(self) -> LicenseStatus:
        code = self._read_installed_code()
        if not code:
            return LicenseStatus(active=False, device_id=self.device_id())
        try:
            payload = verify_license_code(code, expected_device_id=self.device_id())
            return _status_from_payload(payload, self.device_id())
        except LicenseError as exc:
            return LicenseStatus(active=False, device_id=self.device_id(), reason=str(exc))

    def activate(self, code: str) -> LicenseStatus:
        payload = verify_license_code(code, expected_device_id=self.device_id())
        status = _status_from_payload(payload, self.device_id())
        if not status.active:
            raise LicenseError(status.reason or "授权码不可用")
        self.license_file.parent.mkdir(parents=True, exist_ok=True)
        self.license_file.write_text(
            json.dumps(
                {"code": normalize_license_code(code), "activated_at": datetime.now().isoformat(timespec="seconds")},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        return status

    def activate_from_file(self, path: Path) -> LicenseStatus:
        text = path.read_text(encoding="utf-8").strip()
        try:
            data = json.loads(text)
            if isinstance(data, dict) and data.get("code"):
                text = str(data["code"])
        except (ValueError, TypeError):
            pass
        return self.activate(text)

    def clear(self) -> None:
        if self.license_file.exists():
            self.license_file.unlink()

    def image_search_usage_status(self) -> UsageStatus:
        today = date.today().isoformat()
        status = self.status()
        if status.is_member:
            return UsageStatus(used=0, limit=None, remaining=None, date=today)
        used = self._image_search_count_for(today)
        remaining = max(0, FREE_DAILY_IMAGE_SEARCH_LIMIT - used)
        return UsageStatus(used=used, limit=FREE_DAILY_IMAGE_SEARCH_LIMIT, remaining=remaining, date=today)

    def consume_image_search_quota(self) -> UsageStatus:
        today = date.today().isoformat()
        status = self.status()
        if status.is_member:
            return UsageStatus(used=0, limit=None, remaining=None, date=today)
        used = self._image_search_count_for(today)
        if used >= FREE_DAILY_IMAGE_SEARCH_LIMIT:
            raise LicenseError(f"免费版每天最多以图搜图 {FREE_DAILY_IMAGE_SEARCH_LIMIT} 次，今天已用完")
        data = self._read_usage()
        data["image_search"] = {"date": today, "count": used + 1}
        self._write_usage(data)
        remaining = max(0, FREE_DAILY_IMAGE_SEARCH_LIMIT - used - 1)
        return UsageStatus(used=used + 1, limit=FREE_DAILY_IMAGE_SEARCH_LIMIT, remaining=remaining, date=today)

    def _read_installed_code(self) -> str | None:
        if not self.license_file.exists():
            return None
        try:
            raw = self.license_file.read_text(encoding="utf-8").strip()
        except OSError:
            return None
        try:
            data = json.loads(raw)
            code = data.get("code") if isinstance(data, dict) else None
            if code:
                return str(code)
        except (ValueError, TypeError):
            pass
        return raw or None

    def _image_search_count_for(self, day: str) -> int:
        data = self._read_usage()
        entry = data.get("image_search")
        if not isinstance(entry, dict) or entry.get("date") != day:
            return 0
        try:
            return max(0, int(entry.get("count", 0)))
        except (TypeError, ValueError):
            return 0

    def _read_usage(self) -> dict[str, Any]:
        if not self.usage_file.exists():
            return {}
        try:
            data = json.loads(self.usage_file.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def _write_usage(self, data: dict[str, Any]) -> None:
        self.usage_file.parent.mkdir(parents=True, exist_ok=True)
        self.usage_file.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def current_device_id() -> str:
    raw = f"{platform.node()}-{uuid.getnode()}"
    digest = hashlib.sha256(raw.encode("utf-8", errors="ignore")).hexdigest().upper()
    return "-".join((digest[0:4], digest[4:8], digest[8:12], digest[12:16]))


def create_license_code(
    licensed_to: str,
    expires_at: str,
    device_id: str = "*",
    plan: str = "会员版",
    features: list[str] | None = None,
    license_id: str | None = None,
) -> str:
    license_id = license_id or uuid.uuid4().hex[:12].upper()
    payload = {
        "license_id": license_id,
        "plan": plan or "会员版",
        "licensed_to": licensed_to,
        "expires_at": expires_at,
        "device_id": device_id.strip().upper() or "*",
        "features": features or ["image_search_unlimited", "batch_unlimited"],
        "issued_at": datetime.now().isoformat(timespec="seconds"),
    }
    _parse_expiry(payload["expires_at"])
    payload_bytes = _canonical_json(payload)
    signature = _sign(payload_bytes)
    return f"{LICENSE_PREFIX}-{_b64encode(payload_bytes)}.{_b64encode(signature)}"


def verify_license_code(code: str, expected_device_id: str | None = None) -> dict[str, Any]:
    normalized = normalize_license_code(code)
    if not normalized.startswith(f"{LICENSE_PREFIX}-"):
        raise LicenseError("授权码格式错误")
    body = normalized[len(LICENSE_PREFIX) + 1:]
    try:
        payload_part, signature_part = body.split(".", 1)
        payload_bytes = _b64decode(payload_part)
        signature = _b64decode(signature_part)
        payload = json.loads(payload_bytes.decode("utf-8"))
        expected_signature = _sign(_canonical_json(payload))
        if not hmac.compare_digest(signature, expected_signature):
            raise LicenseError("授权码签名无效")
        _validate_payload(payload, expected_device_id)
        return payload
    except LicenseError:
        raise
    except Exception as exc:
        raise LicenseError("授权码无法解析") from exc


def normalize_license_code(code: str) -> str:
    return re.sub(r"\s+", "", code.strip())


def _status_from_payload(payload: dict[str, Any], device_id: str) -> LicenseStatus:
    expires_at = str(payload.get("expires_at", ""))
    expiry = _parse_expiry(expires_at)
    if date.today() > expiry:
        return LicenseStatus(active=False, device_id=device_id, reason=f"授权已于 {expires_at} 到期")
    return LicenseStatus(
        active=True,
        plan=str(payload.get("plan") or "会员版"),
        licensed_to=str(payload.get("licensed_to") or ""),
        expires_at=expires_at,
        device_id=device_id,
    )


def _validate_payload(payload: dict[str, Any], expected_device_id: str | None) -> None:
    for key in ("license_id", "plan", "expires_at", "device_id"):
        if not payload.get(key):
            raise LicenseError(f"授权码缺少 {key}")
    expiry = _parse_expiry(str(payload["expires_at"]))
    if date.today() > expiry:
        raise LicenseError(f"授权已于 {payload['expires_at']} 到期")
    license_device = str(payload.get("device_id", "")).strip().upper()
    if expected_device_id and license_device not in {"*", expected_device_id.upper()}:
        raise LicenseError("授权码不属于本机")


def _parse_expiry(value: str) -> date:
    try:
        return datetime.strptime(value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise LicenseError("到期日期格式应为 YYYY-MM-DD") from exc


def _canonical_json(payload: dict[str, Any]) -> bytes:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _sign(payload_bytes: bytes) -> bytes:
    return hmac.new(DEFAULT_LICENSE_SECRET, payload_bytes, hashlib.sha256).digest()


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)
