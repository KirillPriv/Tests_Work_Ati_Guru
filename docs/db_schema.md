# Схема БД

## Таблицы

### `orders`

- `id` — PK
- `number` — бизнес-номер заказа, уникальный
- `total_amount` — сумма заказа
- `payment_status` — `unpaid | partially_paid | paid`
- `created_at`
- `updated_at`

### `payments`

- `id` — PK
- `order_id` — FK -> `orders.id`
- `method` — `cash | acquiring`
- `status` — `pending | succeeded | failed | refunded | partially_refunded`
- `amount` — сумма платежа
- `refunded_amount` — сумма возвратов
- `currency` — валюта
- `paid_at`
- `created_at`
- `updated_at`

### `bank_payments`

- `id` — PK
- `payment_id` — unique FK -> `payments.id`
- `external_payment_id` — уникальный ID платежа в банке
- `status` — `created | pending | paid | failed | not_found`
- `amount` — сумма по данным банка
- `paid_at`
- `last_checked_at`
- `last_error`
- `raw_payload` — JSON строкой
- `created_at`
- `updated_at`

## Связи

- один `order` имеет много `payments`
- один `payment` может иметь ноль или одну запись `bank_payment`

## Mermaid

```mermaid
erDiagram
    orders ||--o{ payments : has
    payments ||--o| bank_payments : mirrors

    orders {
        int id PK
        string number UK
        decimal total_amount
        string payment_status
        datetime created_at
        datetime updated_at
    }

    payments {
        int id PK
        int order_id FK
        string method
        string status
        decimal amount
        decimal refunded_amount
        string currency
        datetime paid_at
        datetime created_at
        datetime updated_at
    }

    bank_payments {
        int id PK
        int payment_id FK
        string external_payment_id UK
        string status
        decimal amount
        datetime paid_at
        datetime last_checked_at
        string last_error
        text raw_payload
        datetime created_at
        datetime updated_at
    }
```
