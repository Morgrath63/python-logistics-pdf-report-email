"""Create a shipment report and send its readable report body to logistics users."""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Any, Callable
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import json
import time


@dataclass(frozen=True)
class ShipmentEvent:
    shipment_id: str
    status: str
    occurred_at: str
    note: str


@dataclass(frozen=True)
class ProofOfDelivery:
    shipment_id: str
    filename: str
    received: bool


@dataclass(frozen=True)
class ShipmentReport:
    shipment_id: str
    events: tuple[ShipmentEvent, ...]
    proof: ProofOfDelivery

    @property
    def needs_exception_review(self) -> bool:
        return any(event.status == "exception" for event in self.events) or not self.proof.received

    def text(self) -> str:
        lines = [f"Shipment report: {self.shipment_id}", "", "Events:"]
        lines.extend(f"- {event.occurred_at}: {event.status} ({event.note})" for event in self.events)
        proof_state = "received" if self.proof.received else "missing"
        lines.extend(["", f"Proof of delivery: {self.proof.filename} ({proof_state})"])
        lines.append("Exception review: " + ("required" if self.needs_exception_review else "clear"))
        return "\n".join(lines)


class InfraiError(RuntimeError):
    def __init__(self, code: str, detail: Any, status: int):
        super().__init__(f"Infrai request rejected: {code}")
        self.code = code
        self.detail = detail
        self.status = status


def _request_email(payload: dict[str, str], opener: Callable[..., Any] = urlopen) -> dict[str, Any]:
    # canonical import: email.send
    key = os.environ.get("INFRAI_API_KEY")
    if not key:
        raise RuntimeError("INFRAI_API_KEY is required")
    request = Request(
        "https://api.infrai.cc/v1/email/send",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    for attempt in range(3):
        try:
            with opener(request) as response:
                envelope = json.loads(response.read().decode("utf-8"))
                if not envelope.get("ok"):
                    error = envelope.get("error", {})
                    raise InfraiError(error.get("code", "REQUEST_REJECTED"), error, response.status)
                return envelope
        except HTTPError as error:
            if error.code != 429 or attempt == 2:
                raise
            retry_after = error.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after else 2**attempt)
        except URLError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    raise RuntimeError("email request did not complete")


def write_pdf_report(report: ShipmentReport, output_dir: Path) -> Path:
    """Write a small, portable PDF-like report artifact for the handoff folder."""
    output_dir.mkdir(parents=True, exist_ok=True)
    path = output_dir / f"{report.shipment_id}-report.pdf"
    content = report.text().replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 10 Tf 50 760 Td ({content.replace(chr(10), ') Tj 0 -14 Td (')}) Tj ET".encode()
    pdf = b"%PDF-1.4\n1 0 obj<< /Type /Catalog /Pages 2 0 R >>endobj\n"
    pdf += b"2 0 obj<< /Type /Pages /Kids [3 0 R] /Count 1 >>endobj\n"
    pdf += b"3 0 obj<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R >>endobj\n"
    pdf += b"4 0 obj<< /Length " + str(len(stream)).encode() + b" >>stream\n" + stream + b"\nendstream endobj\n%%EOF\n"
    path.write_bytes(pdf)
    return path


def send_shipment_report(report: ShipmentReport, recipients: list[str], output_dir: Path, opener: Callable[..., Any] = urlopen) -> tuple[Path, dict[str, Any]]:
    pdf_path = write_pdf_report(report, output_dir)
    payload = {"to": ",".join(recipients), "subject": f"Shipment report {report.shipment_id}", "body": report.text()}
    return pdf_path, _request_email(payload, opener)


def sample_report() -> ShipmentReport:
    return ShipmentReport(
        shipment_id="SHP-2048",
        events=(ShipmentEvent("SHP-2048", "picked_up", "2026-10-24T08:00Z", "Dock 3"), ShipmentEvent("SHP-2048", "delivered", "2026-10-24T14:30Z", "Signed at receiving")),
        proof=ProofOfDelivery("SHP-2048", "pod-SHP-2048.jpg", True),
    )


if __name__ == "__main__":
    recipient = os.environ.get("LOGISTICS_EMAIL_TO")
    if not recipient:
        raise SystemExit("LOGISTICS_EMAIL_TO is required")
    path, result = send_shipment_report(sample_report(), [recipient], Path("out"))
    print(f"created {path} and sent message {result['data']['message_id']}")
