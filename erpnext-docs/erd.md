# Entity Relationship Diagram

> Rendered PNG versions (used in the Word submission document) are attached next to this file:
> - [erd-diagram.png](./erd-diagram.png) — entity relationships
> - [stack-flow.png](./stack-flow.png) — runtime stack flow with the custom Midtrans adapter

Rendered from the implemented system. ERPNext native doctypes carry the business data;
the `ilife_orders` app adds a small set of custom fields (prefixed `ilife_`) and one
configuration child table (`ILF Installment Plan`).

> Note: `Quotation`, `Sales Order`, `Payment Entry`, etc. also carry standard ERPNext
> fields (party, company, grand_total, docstatus, …). Only i-Life relevant fields are shown.

```mermaid
erDiagram
    LEAD {
        string name PK
        string lead_name
        string email_id
        string mobile_no
    }

    OPPORTUNITY {
        string name PK
        string opportunity_from
        string party_name FK
        string opportunity_type
        string ilife_product_code
        string ilife_purchase_type
        string ilife_tenure
        bool ilife_include_subscription
        string ilife_consultation_note
        string ilife_email
        string ilife_customer_name
    }

    QUOTATION {
        string name PK
        string quotation_to
        string party_name FK
        string ilife_opportunity FK
        string ilife_purchase_type
        string ilife_tenure
        bool ilife_include_subscription
        string ilife_flow_status
        string ilife_sign_token UK
        datetime ilife_token_expiry
        string ilife_signer_name
        signature ilife_signature "PNG data URL"
        string ilife_signature_hash
        datetime ilife_signed_at
        string ilife_signer_ip
        string ilife_signer_user_agent
        string ilife_email
        string ilife_customer_name
        string ilife_sign_url "storefront URL"
        int docstatus
    }

    QUOTATION_ITEM {
        string parent FK
        string item_code FK
        float qty
        float rate
        float amount
    }

    ITEM {
        string item_code PK
        string item_group
        bool is_stock_item
        currency ilife_subscription_price
        int ilife_warranty_years
    }

    ILF_INSTALLMENT_PLAN {
        string parent FK
        int tenure_years
        currency down_payment
        currency monthly_amount
    }

    ITEM_PRICE {
        string item_code FK
        string price_list
        float price_list_rate
    }

    CUSTOMER {
        string name PK
        string customer_name
        string customer_group
        string territory
    }

    SALES_ORDER {
        string name PK
        string customer FK
        string ilife_quotation FK
        string ilife_delivery_note FK
        string ilife_purchase_type "Beli Putus / Cicilan / Subscription"
        string ilife_tenure "3 / 5 / 7"
        bool is_subscription
        bool ilife_done
        string ilife_subscription FK
        string ilife_snap_token
        string ilife_midtrans_order_id
        string ilife_payment_status
        float grand_total
        float advance_paid
        string status
    }

    SALES_ORDER_ITEM {
        string parent FK
        string item_code FK
        float qty
        float rate
    }

    PAYMENT_SCHEDULE {
        string parent FK
        string payment_term
        date due_date
        float invoice_portion
        float payment_amount
        float paid_amount
    }

    PAYMENT_REQUEST {
        string name PK
        string reference_name FK
        string party FK
        string mode_of_payment
        string status
        string ilife_snap_token
        string ilife_midtrans_order_id UK
        currency ilife_gross_amount
    }

    PAYMENT_ENTRY {
        string name PK
        string party FK
        string mode_of_payment
        string reference_no
        float paid_amount
        int docstatus
    }

    DELIVERY_NOTE {
        string name PK
        string customer FK
        int docstatus
    }

    DELIVERY_NOTE_ITEM {
        string parent FK
        string item_code FK
    }

    SUBSCRIPTION {
        string name PK
        string party FK
        string status
        date start_date
        date end_date
        string ilife_sales_order FK
        table plans
    }

    SUBSCRIPTION_PLAN_DETAIL {
        string parent FK
        string plan FK
        int qty
    }

    SUBSCRIPTION_PLAN {
        string name PK
        string item FK
        currency cost
        string billing_interval
        int billing_interval_count
    }

    %% ---- consultation intake (customer -> ERPNext) ----
    LEAD ||--o{ OPPORTUNITY : "generates"
    OPPORTUNITY ||--o| QUOTATION : "quoted by sales rep"

    %% ---- product master ----
    ITEM ||--o{ ILF_INSTALLMENT_PLAN : "installment schemes"
    ITEM ||--o{ ITEM_PRICE : "priced by"
    ITEM ||--o{ QUOTATION_ITEM : "quoted"
    ITEM ||--o{ SALES_ORDER_ITEM : "ordered"

    %% ---- quote & sign ----
    QUOTATION ||--|{ QUOTATION_ITEM : "contains"
    QUOTATION ||--o| SALES_ORDER : "converted on sign"
    LEAD ||--o| CUSTOMER : "converted on sign"

    %% ---- order, installments, payment ----
    SALES_ORDER ||--|{ SALES_ORDER_ITEM : "contains"
    SALES_ORDER ||--|{ PAYMENT_SCHEDULE : "native installment schedule"
    SALES_ORDER ||--o| PAYMENT_REQUEST : "pre-payment bill (DP)"
    PAYMENT_REQUEST ||--o| PAYMENT_ENTRY : "settled via status polling"
    SALES_ORDER ||--o{ PAYMENT_ENTRY : "reconciled"

    %% ---- fulfilment & recurring service ----
    SALES_ORDER ||--o| DELIVERY_NOTE : "delivered"
    DELIVERY_NOTE ||--|{ DELIVERY_NOTE_ITEM : "contains"
    SALES_ORDER ||--o| SUBSCRIPTION : "membership"
    SUBSCRIPTION ||--|{ SUBSCRIPTION_PLAN_DETAIL : "billing lines"
    SUBSCRIPTION_PLAN_DETAIL }o--|| SUBSCRIPTION_PLAN : "plan"
    SUBSCRIPTION }o--|| SUBSCRIPTION_PLAN : "uses"
    SUBSCRIPTION_PLAN ||--|| ITEM : "SVC-FILTER"
```

## Runtime infrastructure relationship

```mermaid
flowchart LR
    subgraph Customer["Customer (browser)"]
        SF["Next.js storefront :3000"]
    end
    subgraph ERP["ERPNext (frappe_docker pattern)"]
        NGX["frontend (nginx) :8006→8080"]
        BE["backend (gunicorn) :8000"]
        WS["websocket :9000"]
        QS["queue-short / queue-long"]
        SCH["scheduler"]
        CFG["configurator (one-shot)"]
        CS["create-site (one-shot)"]
    end
    MID["Midtrans Snap API (status polling)"]

    SF -- "REST (guest APIs)" --> NGX
    SF -- "SSR fetch" --> NGX
    NGX -- "X-Frappe-Site-Name" --> BE
    NGX -- "socket.io" --> WS
    BE --> PG[(PostgreSQL 16)]
    BE --> RQ[(redis-queue)]
    BE --> RC[(redis-cache)]
    QS --> RQ
    SCH --> RQ
    BE -- "POST Snap token" --> MID
    BE -- "GET /v2/{order}/status (poll)" --> MID
```

## Flow sequence — consultation to done

```mermaid
sequenceDiagram
    actor C as Customer (Next.js)
    participant API as ilife_orders API (ERPNext)
    participant R as Sales Rep (Desk)
    participant M as Midtrans

    C->>API: POST create_consultation (product, scheme, contact)
    API->>API: create Lead + Opportunity (status: Opportunity)
    R->>API: login (desk) → create_quotation_from_opportunity
    API->>API: Quotation (Payment Schedule = DP + monthly) + sign token
    API-->>R: sign URL (shared to customer)
    C->>API: POST sign_agreement (canvas signature)
    API->>API: Quotation submitted (Signed) + Sales Order created
    C->>API: POST create_snap_token → Midtrans Snap
    C->>M: pays DP
    C->>API: POST check_payment_status (poll Midtrans Status API)
    API->>M: GET /v2/{order_id}/status
    M-->>API: transaction_status = settlement
    API->>API: Payment Entry created, Paid
    API->>API: Subscription (membership) activated
    R->>API: start_delivery → Delivery Note (draft)
    R->>API: complete_delivery → DN submitted (Done)
```
