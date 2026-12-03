"""Message delivery, schedule text generation, and inbound operator logs."""
import base64
import hashlib
import hmac
import re
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone

from apps.audit.models import PumpLog
from apps.core.models import Pump, Scheme

from .models import Message


class MessageDeliveryError(Exception):
    """Raised when a message backend cannot be configured or reached."""


class InboundLogError(ValueError):
    """Raised when an inbound operator reading is invalid or unassigned."""


class MessageBackend:
    """Base interface for outgoing SMS, WhatsApp, or console messages."""

    def send(self, phone: str, body: str, channel: str = "console") -> Message:
        raise NotImplementedError


class ConsoleOutboxBackend(MessageBackend):
    """Persist outbound messages for the demo without contacting a provider."""

    def send(self, phone: str, body: str, channel: str = "console") -> Message:
        return Message.objects.create(
            direction=Message.Direction.OUTBOUND,
            phone=phone,
            channel=Message.Channel.CONSOLE,
            body=body,
            status=Message.Status.PENDING,
        )


class TwilioBackend(MessageBackend):
    """Send SMS or WhatsApp messages through Twilio's REST API."""

    def send(self, phone: str, body: str, channel: str = "sms") -> Message:
        sid = getattr(settings, "TWILIO_ACCOUNT_SID", "")
        token = getattr(settings, "TWILIO_AUTH_TOKEN", "")
        sender = getattr(settings, "TWILIO_FROM", "")
        if not (sid and token and sender):
            raise MessageDeliveryError(
                "Twilio requires TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, and TWILIO_FROM."
            )
        if channel not in {Message.Channel.SMS, Message.Channel.WHATSAPP}:
            channel = Message.Channel.SMS
        recipient = phone
        if channel == Message.Channel.WHATSAPP:
            recipient = recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"
            sender = sender if sender.startswith("whatsapp:") else f"whatsapp:{sender}"
        payload = urlencode({"To": recipient, "From": sender, "Body": body}).encode()
        request = Request(
            f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        request.add_header("Authorization", "Basic " + base64.b64encode(f"{sid}:{token}".encode()).decode())
        status = Message.Status.SENT
        try:
            with urlopen(request, timeout=15) as response:
                if response.status >= 400:
                    status = Message.Status.FAILED
        except Exception as exc:
            status = Message.Status.FAILED
            error = str(exc)
        else:
            error = ""
        return Message.objects.create(
            direction=Message.Direction.OUTBOUND,
            phone=phone,
            channel=channel,
            body=body if not error else f"{body}\n\nDelivery error: {error}",
            status=status,
        )


def get_message_backend(name: str | None = None) -> MessageBackend:
    """Return the configured message backend."""
    backend = (name or getattr(settings, "MESSAGING_BACKEND", "console")).lower()
    if backend == "console":
        return ConsoleOutboxBackend()
    if backend == "twilio":
        return TwilioBackend()
    raise MessageDeliveryError(f"Unknown MESSAGING_BACKEND: {backend}")


def build_schedule_message(scheme: Scheme, schedules, target_date, language: str = "en") -> str:
    """Render a scheme's schedule rows as one short operator message."""
    rows = sorted(schedules, key=lambda item: (item.start_time, item.pump.name))
    if language == "or":
        lines = [f"ଜଳସେତୁ ପମ୍ପ ସୂଚୀ · {target_date:%d-%m-%Y}", f"ଯୋଜନା: {scheme.name}"]
        lines.extend(
            f"{item.pump.name}: {item.start_time:%H:%M}–{item.end_time:%H:%M} ({item.planned_volume_m3} m³)"
            for item in rows
        )
        lines.append("ଏହା ଏକ ପରାମର୍ଶିତ ସୂଚୀ; ଚାଳକ ନିଜେ ନିଷ୍ପତ୍ତି ନେବେ।")
    else:
        lines = [f"JalSetu pump schedule · {target_date:%d %b %Y}", f"Scheme: {scheme.name}"]
        lines.extend(
            f"{item.pump.name}: {item.start_time:%H:%M}-{item.end_time:%H:%M} ({item.planned_volume_m3} m3)"
            for item in rows
        )
        lines.append("Advisory only; the operator makes the final decision.")
    return "\n".join(lines)


def parse_operator_log(body: str) -> tuple[str, Decimal, Decimal, Decimal | None]:
    """Parse `LOG P1 6.5 42 3.2`; the last canal-level value is optional."""
    match = re.fullmatch(
        r"\s*LOG\s+([A-Za-z0-9_-]+)\s+([0-9]+(?:\.[0-9]{1,2})?)\s+"
        r"([0-9]+(?:\.[0-9]{1,2})?)(?:\s+([0-9]+(?:\.[0-9]{1,2})?))?\s*",
        body,
        flags=re.IGNORECASE,
    )
    if not match:
        raise InboundLogError("Use: LOG P1 <run-hours> <energy-kWh> [canal-level-m]")
    pump_code, run_hours_text, energy_text, canal_level_text = match.groups()
    try:
        run_hours = Decimal(run_hours_text)
        energy_kwh = Decimal(energy_text)
        canal_level = Decimal(canal_level_text) if canal_level_text is not None else None
    except InvalidOperation as exc:
        raise InboundLogError("Reading values must be valid numbers.") from exc
    if run_hours > Decimal("24"):
        raise InboundLogError("Run hours must be between 0 and 24.")
    if energy_kwh > Decimal("99999999.99"):
        raise InboundLogError("Energy use must be below 100,000,000 kWh.")
    if canal_level is not None and canal_level > Decimal("99999.99"):
        raise InboundLogError("Canal level must be below 100,000 m.")
    return pump_code.upper(), run_hours, energy_kwh, canal_level


def normalize_phone(phone: str) -> str:
    """Normalize phone numbers to their final ten digits for Indian demo data."""
    digits = re.sub(r"\D", "", phone)
    return digits[-10:] if len(digits) >= 10 else digits


def resolve_scheme_for_phone(phone: str) -> Scheme:
    """Find the single scheme whose configured operator phone sent the log."""
    normalized = normalize_phone(phone)
    if not normalized:
        raise InboundLogError("A sender phone number is required.")
    matches = [
        scheme for scheme in Scheme.objects.exclude(operator_phone="")
        if normalize_phone(scheme.operator_phone) == normalized
    ]
    if len(matches) != 1:
        raise InboundLogError(
            "This phone number is not assigned to exactly one scheme. Ask an official to check the operator contact."
        )
    return matches[0]


def resolve_pump(scheme: Scheme, pump_code: str) -> Pump:
    """Resolve compact pump codes like P1 to a pump name within one scheme."""
    requested = re.sub(r"[^A-Z0-9]", "", pump_code.upper())
    matches = []
    for pump in Pump.objects.filter(scheme=scheme):
        normalized_name = re.sub(r"[^A-Z0-9]", "", pump.name.upper())
        if normalized_name == requested:
            matches.append(pump)
            continue
        code_match = re.fullmatch(r"P(\d+)", requested)
        name_match = re.fullmatch(r"(?:PUMP|P)(\d+)", normalized_name)
        if code_match and name_match and int(code_match.group(1)) == int(name_match.group(1)):
            matches.append(pump)
    if len(matches) != 1:
        raise InboundLogError(f"Could not find one pump matching {pump_code} in {scheme.name}.")
    return matches[0]


def process_inbound_log(
    *,
    phone: str,
    body: str,
    channel: str = Message.Channel.SMS,
    scheme: Scheme | None = None,
    backend: MessageBackend | None = None,
) -> tuple[PumpLog, Message]:
    """Record an inbound message, create its pump log, and enqueue confirmation."""
    if channel not in {Message.Channel.SMS, Message.Channel.WHATSAPP}:
        channel = Message.Channel.SMS
    inbound = Message.objects.create(
        direction=Message.Direction.INBOUND,
        phone=phone,
        channel=channel,
        body=body,
        status=Message.Status.RECEIVED,
    )
    try:
        pump_code, run_hours, energy_kwh, canal_level = parse_operator_log(body)
        target_scheme = scheme or resolve_scheme_for_phone(phone)
        pump = resolve_pump(target_scheme, pump_code)
        log = PumpLog.objects.create(
            pump=pump,
            date=timezone.localdate(),
            run_hours=run_hours,
            energy_kwh=energy_kwh,
            canal_level_m=canal_level,
            source=(
                PumpLog.Source.WHATSAPP
                if channel == Message.Channel.WHATSAPP
                else PumpLog.Source.SMS
            ),
        )
    except InboundLogError:
        inbound.status = Message.Status.FAILED
        inbound.save(update_fields=("status",))
        raise

    confirmation = f"Log received for {pump.name} at {target_scheme.name}: {run_hours} h, {energy_kwh} kWh. Thank you."
    recipient = phone or f"SIM-{target_scheme.pk}"
    try:
        sender = backend or get_message_backend()
        outbound = sender.send(recipient, confirmation, channel)
    except MessageDeliveryError as exc:
        outbound = Message.objects.create(
            direction=Message.Direction.OUTBOUND,
            phone=recipient,
            channel=channel,
            body=f"{confirmation}\nDelivery error: {exc}",
            status=Message.Status.FAILED,
        )
    return log, outbound


def verify_twilio_signature(request) -> bool:
    """Validate Twilio's webhook signature before accepting unauthenticated posts."""
    token = getattr(settings, "TWILIO_AUTH_TOKEN", "")
    signature = request.headers.get("X-Twilio-Signature", "")
    if not token or not signature:
        return False
    url = getattr(settings, "MESSAGING_WEBHOOK_URL", "") or request.build_absolute_uri()
    parts = [url]
    for key in sorted(request.POST.keys()):
        for value in request.POST.getlist(key):
            parts.append(f"{key}{value}")
    digest = hmac.new(token.encode(), "".join(parts).encode(), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode()
    return hmac.compare_digest(signature, expected)
