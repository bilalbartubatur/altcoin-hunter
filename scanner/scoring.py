from datetime import datetime, timezone

def clamp(value: float, low: float = 0, high: float = 100) -> int:
    return int(round(max(low, min(high, value))))

def freshness_confidence(timestamp: datetime, max_age_minutes: int = 30) -> int:
    age = max(0.0, (datetime.now(timezone.utc) - timestamp).total_seconds() / 60)
    if age >= max_age_minutes:
        return 0
    return clamp(100 * (1 - age / max_age_minutes))

def score_signal(*, opportunity: float, risk: float, security: int | None,
                 data_confidence: int, reasons: list[str] | None = None,
                 warnings: list[str] | None = None, critical_security_failure: bool = False):
    raise TypeError("Use build_signal(asset, hunter, ...) to create a typed signal")

def build_signal(asset, hunter, *, opportunity: float, risk: float,
                 security: int | None, data_confidence: int,
                 reasons=None, warnings=None, critical_security_failure=False, security_source=None, security_required=True):
    from scanner.models import Signal
    notes = list(reasons or [])
    alerts = list(warnings or [])
    confidence = clamp(data_confidence)
    security_status = ("CHECKED" if security_source == "RUGCHECK" else "BASIC_CHECKED") if security is not None else "NOT_ASSESSED"
    if security is None and security_required:
        confidence = min(confidence, 35)
        alerts.append("Security checks did not return a verifiable score; confidence is capped.")
    elif security is None:
        alerts.append("On-chain security is not assessed; review the separate security status before acting.")
    if critical_security_failure:
        alerts.append("Critical security failure: signal vetoed.")
    return Signal(asset=asset, hunter=hunter, opportunity_score=clamp(opportunity),
                  risk_score=clamp(risk), security_score=security,
                  security_status=security_status, security_source=security_source, confidence_score=confidence,
                  reasons=notes, warnings=alerts, vetoed=critical_security_failure)
