# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Design priority is balanced across three roles:

- The cooler manager reconciles member balances, sets milk rates, closes the
  month, records co-op till receipts, and prints statements.
- The intake clerk records morning and evening deliveries at the collection
  desk, often on a tablet.
- The farmer/member checks personal milk, shop credit, statements, and
  repayments, usually on a phone.

## Product Purpose

MaziwaLog is a multi-cooperative ledger for accepted and rejected milk,
agrovet/shop credit, monthly farmer statements, and M-Pesa payment records.
Success means each member and manager can understand how accepted litres,
the applicable rate, shop balance, and payout receipt reconcile.

## Positioning

MaziwaLog records the reconciliation around a cooperative's own cooler till:
accepted milk is valued, shop-book credit is deducted, and the manager records
the receipt after a payout. The app does not send or hold the milk payout.
Farmers may use an M-Pesa STK prompt to repay shop debt; that is separate from
being paid for milk.

## Operating Context

The work happens around a dairy collection centre's weighing desk and
month-end office. A member can deliver in morning and evening sessions.
Rejected litres need a reason and are not paid. Members may receive a
collection slip or agrovet credit note; managers reconcile and print monthly
statements. Farmers access only their own portal data.

## Capabilities and Constraints

- The product is a React/Vite web application backed by a Django API.
- Manager workflows include the collection-day dashboard, member records,
  intake, agrovet credit, rates, M-Pesa repayments, monthly statements, and
  payout receipt recording.
- Clerk workflows focus on intake, members, agrovet credit, and repayment
  requests. Farmers see their own milk and balances and can request an STK
  shop-debt repayment.
- Every cooperative's operational data is scoped to its workspace. Access is
  role-based; a farmer must not see another member's personal or ledger data.
- Money and litre values are recorded to two decimal places. Rejected milk is
  tracked separately from accepted milk.
- A prior open statement month blocks later month-end closing. Paid receipts
  and carried shop balances must remain consistent when statements are
  regenerated.
- No dark theme: the user explicitly requires a light appearance.
- M-Pesa payout cash leaves from the cooperative's own till; the app records
  the receipt rather than disbursing the payout.

## Brand Commitments

- Product name: MaziwaLog.
- Existing identity includes a geometric milk-can mark.
- The application must remain light-themed.
- Use clear, professional language for Kenyan dairy-cooperative work. Do not
  imply that MaziwaLog itself sends milk payouts.

## Evidence on Hand

- Working role-aware React routes and Django endpoints are in
  `frontend/src/App.jsx` and `backend/myapp/views.py`.
- Ledger models and calculations are in `backend/myapp/models.py` and
  `backend/myapp/services.py`.
- Existing print previews are in `frontend/src/components/PrintDocuments.jsx`;
  PDF statements are in `backend/myapp/pdf.py`.
- Brand assets are in `frontend/public/`.
- `frontend/public/landing/collection-centre.jpg` and
  `frontend/public/landing/milk-cooling-tank.jpg` depict an Uganda cooperative,
  not a Kenyan customer. Do not present them as Kenyan evidence.
- No verified customer counts, testimonials, performance benchmarks, or
  Kenyan customer case-study assets are established here; do not fabricate
  them.

## Product Principles

1. Make accepted milk, shop credit, and payout reconciliation understandable
   as one ledger while keeping each transaction type distinct.
2. Optimize role-specific tasks without giving one role priority over the
   others.
3. Keep personal and cooperative records private to their authorized users.
4. Make operational and printed records accurate enough to reconcile at a
   collection-centre counter.
5. Be explicit about what the system records and what the cooperative does
   outside it.
