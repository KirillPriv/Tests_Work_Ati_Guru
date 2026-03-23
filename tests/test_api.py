from datetime import datetime, timezone
from decimal import Decimal

from app.bank.client import BankCheckResponse


def test_create_cash_payment(client):
    response = client.post(
        "/orders/1/payments",
        json={"method": "cash", "amount": "150.00", "currency": "RUB"},
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "succeeded"
    assert body["method"] == "cash"


def test_refund_payment(client):
    payment_response = client.post(
        "/orders/1/payments",
        json={"method": "cash", "amount": "200.00", "currency": "RUB"},
    )

    response = client.post(f"/payments/{payment_response.json()['id']}/refund", json={"amount": "50.00"})

    assert response.status_code == 200
    assert response.json()["status"] == "partially_refunded"


def test_sync_acquiring_payment(client, fake_bank_client):
    payment_response = client.post(
        "/orders/1/payments",
        json={"method": "acquiring", "amount": "200.00", "currency": "RUB"},
    )
    payment_id = payment_response.json()["id"]
    external_payment_id = payment_response.json()["bank_payment"]["external_payment_id"]
    fake_bank_client.check_payload = BankCheckResponse(
        external_payment_id=external_payment_id,
        amount=Decimal("200.00"),
        status="paid",
        paid_at=datetime(2026, 3, 19, 10, 0, tzinfo=timezone.utc),
        raw_payload='{"status":"paid"}',
    )

    response = client.post(f"/payments/{payment_id}/sync")

    assert response.status_code == 200
    assert response.json()["status"] == "succeeded"
