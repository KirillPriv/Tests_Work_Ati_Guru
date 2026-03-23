from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import DateTime, ForeignKey, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.enums import OrderPaymentStatus, PaymentStatus
from app.exceptions import PaymentStateError, ValidationError


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class Order(TimestampMixin, Base):
    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    payment_status: Mapped[str] = mapped_column(String(32), default=OrderPaymentStatus.UNPAID.value)

    payments: Mapped[list["Payment"]] = relationship(back_populates="order", cascade="all, delete-orphan")

    def effective_paid_amount(self) -> Decimal:
        total = Decimal("0.00")
        for payment in self.payments:
            total += payment.effective_captured_amount()
        return total

    def refresh_payment_status(self) -> None:
        paid_amount = self.effective_paid_amount()
        if paid_amount <= Decimal("0.00"):
            self.payment_status = OrderPaymentStatus.UNPAID.value
        elif paid_amount < self.total_amount:
            self.payment_status = OrderPaymentStatus.PARTIALLY_PAID.value
        else:
            self.payment_status = OrderPaymentStatus.PAID.value


class Payment(TimestampMixin, Base):
    __tablename__ = "payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(ForeignKey("orders.id"), index=True)
    method: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32), default=PaymentStatus.PENDING.value)
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    refunded_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0.00"))
    currency: Mapped[str] = mapped_column(String(3), default="RUB")
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order: Mapped["Order"] = relationship(back_populates="payments")
    bank_payment: Mapped["BankPayment | None"] = relationship(
        back_populates="payment",
        uselist=False,
        cascade="all, delete-orphan",
    )

    def deposit(self) -> None:
        if self.status not in {PaymentStatus.PENDING.value, PaymentStatus.FAILED.value}:
            raise PaymentStateError("Payment cannot be deposited from current state.")
        self.status = PaymentStatus.SUCCEEDED.value
        self.paid_at = utcnow()

    def fail(self) -> None:
        if self.status == PaymentStatus.SUCCEEDED.value and self.refunded_amount < self.amount:
            raise PaymentStateError("Successful payment cannot be marked failed without refund.")
        self.status = PaymentStatus.FAILED.value

    def refund(self, amount: Decimal) -> None:
        if amount <= Decimal("0.00"):
            raise ValidationError("Refund amount must be positive.")
        available = self.amount - self.refunded_amount
        if self.status not in {PaymentStatus.SUCCEEDED.value, PaymentStatus.PARTIALLY_REFUNDED.value}:
            raise PaymentStateError("Only successful payments can be refunded.")
        if amount > available:
            raise PaymentStateError("Refund amount exceeds available captured amount.")

        self.refunded_amount += amount
        if self.refunded_amount == self.amount:
            self.status = PaymentStatus.REFUNDED.value
        else:
            self.status = PaymentStatus.PARTIALLY_REFUNDED.value

    def effective_captured_amount(self) -> Decimal:
        if self.status in {
            PaymentStatus.SUCCEEDED.value,
            PaymentStatus.PARTIALLY_REFUNDED.value,
            PaymentStatus.REFUNDED.value,
        }:
            return self.amount - self.refunded_amount
        return Decimal("0.00")


class BankPayment(TimestampMixin, Base):
    __tablename__ = "bank_payments"

    id: Mapped[int] = mapped_column(primary_key=True)
    payment_id: Mapped[int] = mapped_column(ForeignKey("payments.id"), unique=True)
    external_payment_id: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    status: Mapped[str] = mapped_column(String(32))
    amount: Mapped[Decimal] = mapped_column(Numeric(12, 2))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    raw_payload: Mapped[str | None] = mapped_column(Text, nullable=True)

    payment: Mapped["Payment"] = relationship(back_populates="bank_payment")
