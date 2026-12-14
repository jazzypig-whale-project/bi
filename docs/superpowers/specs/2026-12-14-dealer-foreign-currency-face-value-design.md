# Dealer foreign-currency sales in ₽ — design

Date: 2026-12-14. Status: **APPROVED** by the owner 2026-12-14.

## Intent

The dealer started selling certificates in currencies other than RUB (TRY, AED, EUR, PLN, USD;
FX rates come from XE automatically). Dashboard cards that show money must express those sales in
rubles at the rate that applied when the sale was quoted, so foreign and RUB sales can be read and
summed together. The owner chose to extend the cards that are affected and add new cards where the
existing ones cannot see foreign sales.

## Facts (verified on prod through Metabase, 2026-12-14)

- Dealer DB (Metabase database 3). `dealer_order.face_currency` is RUB for ~125k orders. Foreign
  COMPLETED orders: TRY 35, AED 3, EUR 2, PLN 1 (all from 2026-12-14), USD 2 (since 2026-11-06).
  `price_currency` is always RUB. `dealer_pack_line.face_currency` is RUB only (230 lines).
- Every `dealer_order` has a `quote_id`. `quote` freezes the rate at quote time: `fx_rate`
  (face currency → RUB, `1.0` for RUB), `fx_rate_id` → `fx_rate` table, `markup_bps`.
- Units: `face_amount` is minor units of the face currency. `face_amount × quote.fx_rate` is minor
  units of RUB. Checked against `price_amount = face × fx_rate × (1 + markup_bps/10000)`:
  USD 200 × 81.83 × 1.5 = 24549 ✓, PLN 3000 × 19.9869 × 1.5 = 89942 ✓.
- Foreign vouchers are bought from supplier `giftery` (`supplier_purchase.supplier_code`), never from
  the legacy orchestrator. RUB vouchers come from `orchestrator`. So the legacy DB (database 2)
  contains no foreign sales, and nothing foreign is counted there.
- `fx_rate` holds XE rates for 20 currencies → RUB since 2026-12-11, plus two MANUAL USD rows before.
  Not read by this design (the quote's frozen rate is used instead).

## Goals / non-goals / anti-goals

- Goal: dealer face value in ₽ at the quote-time rate, with foreign sales merged into the client's
  own series.
- Goal: foreign-currency sales visible on the dashboard next to the legacy totals, which cannot see
  them.
- Non-goal: revenue (`price_amount`) and margin (supplier cost in USD). Possible follow-up.
- Non-goal: a combined cross-database total card.
- Anti-goal: a foreign amount added to rubles unconverted; any sale counted in both databases.

## Constraints

- Read-only `metabase` role, `statement_timeout=30s`; the quote join is by primary key.
- A Metabase native query reads one database, so legacy cards cannot include dealer data.
- Cards are managed as code (`cards/*.yaml`, `dashboards/*.yaml`, `./mbc apply`).

## Approaches

- **Frozen quote rate, native SQL cards (picked).** Join `quote` on `dealer_order.quote_id`, value =
  `face_amount × q.fx_rate / 100`. Exact: it is the rate the dealer actually priced with.
- Look up `fx_rate` history by `completed_at`. Rejected: it reproduces a stored number less
  exactly (XE updates a few times a day, early USD rows are MANUAL) and costs a heavier query.
- A Metabase model/metric for "₽ face value". Rejected: `mbc` does not manage models.
- Owner's choices in the conversation: measure = face value at the frozen rate (not price, not
  margin); scope = option B (change the dealer card, note the gap on legacy cards, add two dealer
  cards); in the by-client card foreign sales merge into the client's series.

## Design

### Changed card — `pca-certificate-face-value-by-day-by-client-dealer` (database 3)

- Orders part: `JOIN quote q ON q.id = o.quote_id`; amount = `o.face_amount * q.fx_rate`
  (RUB minor units). The series label is the client only — the currency suffix is dropped for
  orders. Output stays `/ 100.0` → rubles.
- Bulk part (`dealer_pack_line`) has no quote/rate. RUB lines unchanged. A non-RUB pack line keeps
  its own visible series `Bulk — <client> (<currency>, unconverted)` rather than being added to
  rubles (does not occur today).
- Description and SQL comments updated: foreign orders converted at the quote's frozen rate; series
  are per client across currencies.

### New card — `pca-foreign-sales-face-value-window` (database 3)

- Name "Dealer · Foreign-currency sales face value, ₽". Scalar, `days` template tag (default 7).
- Σ `face_amount × q.fx_rate / 100` over `dealer_order` COMPLETED, `face_currency <> 'RUB'`,
  `completed_at >= now() - days`. 0 when none. Suffix ` ₽`, 0 decimals.
- Placement: Orders tab, row 32. `dc-certificates-sent-window` → col 0 width 8,
  `dc-certificates-sent-face-value-window` → col 8 width 8, new dashcard col 16 width 8, height 3.
  Mapped to the Days filter (`821ec3b1`).

### New card — `pca-foreign-sales-face-value-by-day` (database 3)

- Name "Dealer · Foreign-currency sales over time by currency, ₽". Stacked bar, series =
  `face_currency`, value in ₽ as above, bucketed on `completed_at` in Europe/Moscow with
  `date_bin` on the `granularity` tag and the same zero-filled spine as the by-client card.
- Placement: Overview tab, row 9, col 0, 24 × 8, directly under `dc-certificate-face-value-by-day`.
  Every Overview dashcard at row ≥ 9 shifts down by 8. Mapped to Days (`821ec3b1`) and
  Granularity (`3f9a20c7`).

### Legacy cards (database 2) — description only

Append to the description: "RUB vouchers only. Foreign-currency dealer sales (bought from giftery)
are not in this database — see *Dealer · Foreign-currency sales…*." Cards:
`pca-certificate-face-value-by-day`, `pca-certificate-face-value-by-day-by-provider`,
`pca-certificates-sent-face-value-window`, `pca-certificates-sent-window`,
`pca-average-check-by-day`, `pca-certificates-sold-by-denomination`,
`pca-certificate-turnover-by-denomination`. Their SQL header comment ("the dealer buys every voucher it
sells from legacy") becomes "every RUB voucher", since it is no longer true for foreign sales.

Not touched (legacy stock/payments, RUB only): pool total value, provider deposits / deposit
total, top-ups in progress ₽, top-ups created, produced face value by provider, certificates in pool
by denomination, production queue by denomination.

## Testing

Scenario tests in the throwaway-Postgres harness (`tests/sql/`): extend `schema.sql` with the
columns read (`dealer_order.quote_id / face_amount / face_currency`, `quote`, `dealer_pack`,
`dealer_pack_line`). Cases: RUB order unchanged; TRY order converted and merged into its client's
series; two rates on two days give two different ₽ values; window card sums only non-RUB; by-day
card zero-fills buckets and splits by currency. Then `make mbc-validate`, `./mbc diff`, and after a
deliberate `./mbc apply`, compare the live values with a direct query.

## Calls made by Claude (owner may override)

- 0 decimals, ` ₽` suffix, as on the existing cards.
- COMPLETED orders only, same as the current by-client card.
- Non-RUB pack lines: own unconverted series instead of conversion (no rate exists for them).
- Placement and dashcard sizes above.
- No "no rate" series: every order has a quote (verified); an inner join is enough.

## Left to the builder

- Exact SQL shape and series ordering; test fixture details; the `mbc` steps.
