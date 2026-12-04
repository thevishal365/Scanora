import os
from ipaddress import ip_address
import re
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    session_seconds: int = 3600
    result_seconds: int = 1800
    execution_seconds: int = 900
    cleanup_seconds: int = 15
    report_concurrency: int = 2
    provider_concurrency: int = 4
    origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    environment: str = "development"
    provider_enabled: bool = True
    provider_attempts_per_minute: int = 60
    provider_attempts_per_session: int = 60
    trusted_proxies: tuple[str, ...] = ()
    shutdown_seconds: int = 10


def bounded_integer(name: str, default: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = 0
    if not 1 <= value <= maximum:
        raise RuntimeError(f"{name} must be between 1 and {maximum}.")
    return value


def _valid_origin(origin: str, production: bool) -> bool:
    try:
        parsed = urlsplit(origin)
        return bool(
            parsed.scheme in ({"https"} if production else {"http", "https"})
            and parsed.hostname and parsed.username is None and "*" not in origin
            and not any(char.isspace() for char in origin)
            and origin == f"{parsed.scheme}://{parsed.netloc}"
            and (parsed.port is None or 0 < parsed.port <= 65535)
        )
    except ValueError:
        return False


def load_settings() -> Settings:
    environment = os.getenv("SCANORA_ENV", "development").strip().lower()
    if environment not in {"development", "test", "production"}:
        raise RuntimeError("SCANORA_ENV must be development, test or production.")
    production = environment == "production"
    configured_origins = os.getenv("SCANORA_ALLOWED_ORIGINS", "")
    origins = tuple(origin.strip() for origin in configured_origins.split(",") if origin.strip())
    if (production and not origins) or any(not _valid_origin(origin, production) for origin in origins):
        raise RuntimeError("SCANORA_ALLOWED_ORIGINS must contain explicit frontend origins (HTTPS in production).")
    provider_switch = os.getenv("SCANORA_PROVIDER_ENABLED", "1" if environment == "development" else "0").strip()
    if provider_switch not in {"0", "1"}:
        raise RuntimeError("SCANORA_PROVIDER_ENABLED must be 0 or 1.")
    if production and provider_switch == "1":
        for name in ("GEMINI_API_KEY", "GEMINI_MODEL"):
            value = os.getenv(name, "").strip()
            if not value or value.lower() in {
                "change-me", "changeme", "replace-me", "your-api-key",
                "your_api_key_here", "your_model_name", "test", "example",
            }:
                raise RuntimeError(f"Configure {name} for production.")
        if not re.fullmatch(r"(?:models/)?[A-Za-z0-9][A-Za-z0-9._-]{0,99}", os.environ["GEMINI_MODEL"].strip()):
            raise RuntimeError("Configure GEMINI_MODEL with a Gemini model identifier.")
    trusted_proxies = tuple(part.strip() for part in os.getenv("SCANORA_TRUSTED_PROXIES", "").split(",") if part.strip())
    try:
        trusted_proxies = tuple(str(ip_address(part)) for part in trusted_proxies)
    except ValueError:
        raise RuntimeError("SCANORA_TRUSTED_PROXIES must list exact IP addresses.") from None
    if production and any(os.getenv(name, "1") != "1" for name in ("WEB_CONCURRENCY", "SCANORA_REPLICAS")):
        raise RuntimeError("Production requires one worker and one replica.")
    return Settings(
        session_seconds=bounded_integer("SCANORA_SESSION_SECONDS", 3600, 86400),
        result_seconds=bounded_integer("SCANORA_RESULT_SECONDS", 1800, 86400),
        execution_seconds=bounded_integer("SCANORA_EXECUTION_SECONDS", 900, 3600),
        cleanup_seconds=bounded_integer("SCANORA_CLEANUP_SECONDS", 15, 60),
        report_concurrency=bounded_integer("SCANORA_REPORT_CONCURRENCY", 2, 4),
        provider_concurrency=bounded_integer("SCANORA_PROVIDER_CONCURRENCY", 4, 8),
        origins=origins or Settings().origins,
        environment=environment,
        provider_enabled=provider_switch == "1",
        provider_attempts_per_minute=bounded_integer("SCANORA_PROVIDER_ATTEMPTS_PER_MINUTE", 60, 10_000),
        provider_attempts_per_session=bounded_integer("SCANORA_PROVIDER_ATTEMPTS_PER_SESSION", 60, 1_000),
        trusted_proxies=trusted_proxies,
        shutdown_seconds=bounded_integer("SCANORA_SHUTDOWN_SECONDS", 10, 60),
    )
