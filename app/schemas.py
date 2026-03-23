from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field

from app.enums import OrderPaymentStatus, PaymentMethod, PaymentStatus


class PaymentCreateRequest(BaseModel):
    method: PaymentMethod
    amount: Decimal = Field(examples=["100.00"])
    currency: str = Field(default="RUB", min_length=3, max_length=3)


class RefundRequest(BaseModel):
    amount: Decimal = Field(examples=["50.00"])


class BankPaymentResponse(BaseModel):
    id: int
    external_payment_id: str
    status: str
    amount: Decimal
    paid_at: datetime | None
    last_checked_at: datetime | None
    last_error: str | None


class PaymentResponse(BaseModel):
    id: int
    order_id: int
    method: PaymentMethod
    status: PaymentStatus
    amount: Decimal
    refunded_amount: Decimal
    currency: str
    paid_at: datetime | None
    bank_payment: BankPaymentResponse | None

    @classmethod
    def from_model(cls, payment) -> "PaymentResponse":
        bank_payment = None
        if payment.bank_payment:
            bank_payment = BankPaymentResponse(
                id=payment.bank_payment.id,
                external_payment_id=payment.bank_payment.external_payment_id,
                status=payment.bank_payment.status,
                amount=payment.bank_payment.amount,
                paid_at=payment.bank_payment.paid_at,
                last_checked_at=payment.bank_payment.last_checked_at,
                last_error=payment.bank_payment.last_error,
            )
        return cls(
            id=payment.id,
            order_id=payment.order_id,
            method=payment.method,
            status=payment.status,
            amount=payment.amount,
            refunded_amount=payment.refunded_amount,
            currency=payment.currency,
            paid_at=payment.paid_at,
            bank_payment=bank_payment,
        )


class OrderResponse(BaseModel):
    id: int
    number: str
    total_amount: Decimal
    payment_status: OrderPaymentStatus
    paid_amount: Decimal
    payments: list[PaymentResponse]

    @classmethod
    def from_model(cls, order) -> "OrderResponse":
        return cls(
            id=order.id,
            number=order.number,
            total_amount=order.total_amount,
            payment_status=order.payment_status,
            paid_amount=order.effective_paid_amount(),
            payments=[PaymentResponse.from_model(payment) for payment in order.payments],
        )


class ErrorResponse(BaseModel):
    detail: str
