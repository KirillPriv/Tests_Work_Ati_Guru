from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.bank.client import BankCheckResponse
from app.enums import PaymentMethod
from app.exceptions import PaymentLimitError
from app.services.payments import PaymentService


def test_cash_payment_updates_order_status(session, fake_bank_client):
    service = PaymentService(session=session, bank_client=fake_bank_client)

    payment = service.create_payment(order_id=1, method=PaymentMethod.CASH, amount=Decimal("400.00"))

    assert payment.status == "succeeded"
    assert payment.order.payment_status == "partially_paid"
    assert payment.order.effective_paid_amount() == Decimal("400.00")


def test_payment_cannot_exceed_order_total(session, fake_bank_client):
    service = PaymentService(session=session, bank_client=fake_bank_client)

    service.create_payment(order_id=1, method=PaymentMethod.CASH, amount=Decimal("900.00"))

    with pytest.raises(PaymentLimitError):
        service.create_payment(order_id=1, method=PaymentMethod.CASH, amount=Decimal("200.00"))


def test_acquiring_payment_sync_marks_payment_succeeded(session, fake_bank_client):
    service = PaymentService(session=session, bank_client=fake_bank_client)

    payment = service.create_payment(order_id=1, method=PaymentMethod.ACQUIRING, amount=Decimal("250.00"))
    fake_bank_client.check_payload = BankCheckResponse(
        external_payment_id=payment.bank_payment.external_payment_id,
        amount=Decimal("250.00"),
        status="paid",
        paid_at=datetime(2026, 3, 19, 10, 0, tzinfo=timezone.utc),
        raw_payload='{"status":"paid"}',
    )

    updated_payment = service.sync_with_bank(payment.id)

    assert updated_payment.status == "succeeded"
    assert updated_payment.order.payment_status == "partially_paid"
    assert updated_payment.bank_payment.status == "paid"


def test_refund_reduces_effective_paid_amount(session, fake_bank_client):
    service = PaymentService(session=session, bank_client=fake_bank_client)

    payment = service.create_payment(order_id=1, method=PaymentMethod.CASH, amount=Decimal("300.00"))
    updated_payment = service.refund_payment(payment.id, Decimal("100.00"))

    assert updated_payment.status == "partially_refunded"
    assert updated_payment.refunded_amount == Decimal("100.00")
    assert updated_payment.order.effective_paid_amount() == Decimal("200.00")
