from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.bank.client import BankApiClient
from app.enums import BankPaymentStatus, PaymentMethod, PaymentStatus
from app.exceptions import BankApiError, NotFoundError, PaymentLimitError, PaymentStateError, ValidationError
from app.models import BankPayment, Order, Payment
from app.repositories import OrderRepository, PaymentRepository


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _normalize_amount(amount: Decimal) -> Decimal:
    quantized = amount.quantize(Decimal("0.01"))
    if quantized <= Decimal("0.00"):
        raise ValidationError("Amount must be positive.")
    return quantized


@dataclass(slots=True)
class PaymentService:
    session: Session
    bank_client: BankApiClient

    @property
    def orders(self) -> OrderRepository:
        return OrderRepository(self.session)

    @property
    def payments(self) -> PaymentRepository:
        return PaymentRepository(self.session)

    def create_payment(self, order_id: int, method: PaymentMethod, amount: Decimal, currency: str = "RUB") -> Payment:
        amount = _normalize_amount(amount)
        try:
            order = self.orders.get(order_id)
            if order is None:
                raise NotFoundError("Order not found.")

            available_amount = order.total_amount - order.effective_paid_amount()
            if amount > available_amount:
                raise PaymentLimitError("Payment amount exceeds order unpaid amount.")

            payment = Payment(order=order, method=method.value, amount=amount, currency=currency.upper())
            self.session.add(payment)
            self.session.flush()

            if method == PaymentMethod.CASH:
                payment.deposit()
            elif method == PaymentMethod.ACQUIRING:
                start_response = self.bank_client.start_payment(order.number, amount)
                bank_payment = BankPayment(
                    payment=payment,
                    external_payment_id=start_response.external_payment_id,
                    status=BankPaymentStatus.CREATED.value,
                    amount=amount,
                )
                self.session.add(bank_payment)
            else:
                raise ValidationError("Unsupported payment method.")

            order.refresh_payment_status()
            self.session.commit()
            self.session.refresh(payment)
            return payment
        except Exception:
            self.session.rollback()
            raise

    def refund_payment(self, payment_id: int, amount: Decimal) -> Payment:
        amount = _normalize_amount(amount)
        try:
            payment = self.payments.get(payment_id)
            if payment is None:
                raise NotFoundError("Payment not found.")

            payment.refund(amount)
            payment.order.refresh_payment_status()
            self.session.commit()
            self.session.refresh(payment)
            return payment
        except Exception:
            self.session.rollback()
            raise

    def sync_with_bank(self, payment_id: int) -> Payment:
        payment = self.payments.get(payment_id)
        if payment is None:
            raise NotFoundError("Payment not found.")
        if payment.method != PaymentMethod.ACQUIRING.value:
            raise PaymentStateError("Only acquiring payments can be synchronized with bank.")
        if payment.bank_payment is None:
            raise PaymentStateError("Acquiring payment has no linked bank payment.")

        try:
            bank_state = self.bank_client.check_payment(payment.bank_payment.external_payment_id)
            bank_payment = payment.bank_payment
            bank_payment.status = self._map_bank_status(bank_state.status)
            bank_payment.amount = bank_state.amount
            bank_payment.paid_at = bank_state.paid_at
            bank_payment.raw_payload = bank_state.raw_payload
            bank_payment.last_checked_at = _utcnow()
            bank_payment.last_error = None

            if bank_state.amount != payment.amount:
                raise PaymentStateError("Bank payment amount does not match local payment amount.")

            if bank_payment.status == BankPaymentStatus.PAID.value and payment.status == PaymentStatus.PENDING.value:
                payment.deposit()
            elif bank_payment.status in {BankPaymentStatus.FAILED.value, BankPaymentStatus.NOT_FOUND.value} and payment.status == PaymentStatus.PENDING.value:
                payment.fail()

            payment.order.refresh_payment_status()
            self.session.commit()
            self.session.refresh(payment)
            return payment
        except BankApiError as exc:
            payment.bank_payment.last_checked_at = _utcnow()
            payment.bank_payment.last_error = str(exc)
            self.session.commit()
            raise
        except Exception:
            self.session.rollback()
            raise

    @staticmethod
    def _map_bank_status(raw_status: str) -> str:
        mapping = {
            "created": BankPaymentStatus.CREATED.value,
            "pending": BankPaymentStatus.PENDING.value,
            "paid": BankPaymentStatus.PAID.value,
            "failed": BankPaymentStatus.FAILED.value,
            "not_found": BankPaymentStatus.NOT_FOUND.value,
        }
        return mapping.get(raw_status, BankPaymentStatus.PENDING.value)


def seed_orders(session: Session) -> None:
    existing = session.scalar(select(Order.id))
    if existing is not None:
        return

    session.add_all(
        [
            Order(number="ORD-1001", total_amount=Decimal("1000.00")),
            Order(number="ORD-1002", total_amount=Decimal("2500.00")),
            Order(number="ORD-1003", total_amount=Decimal("499.99")),
        ]
    )
    session.commit()
