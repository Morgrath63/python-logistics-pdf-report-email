import json
import os
from pathlib import Path

from report_service import ShipmentEvent, ProofOfDelivery, ShipmentReport, send_shipment_report


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        return json.dumps({"ok": True, "data": {"message_id": "msg-test"}, "metadata": {}}).encode()


def test_missing_proof_requires_exception_review_and_is_sent(tmp_path: Path):
    report = ShipmentReport(
        "SHP-9",
        (ShipmentEvent("SHP-9", "delivered", "2026-10-24T09:00Z", "Left at desk"),),
        ProofOfDelivery("SHP-9", "pod.pdf", False),
    )
    captured = {}

    def opener(request):
        captured["method"] = request.method
        captured["payload"] = json.loads(request.data)
        return FakeResponse()

    os.environ["INFRAI_API_KEY"] = "test-key"
    path, result = send_shipment_report(report, ["ops@example.com"], tmp_path, opener)

    assert report.needs_exception_review is True
    assert "Exception review: required" in captured["payload"]["body"]
    assert captured["method"] == "POST"
    assert path.exists() and path.read_bytes().startswith(b"%PDF")
    assert result["data"]["message_id"] == "msg-test"
