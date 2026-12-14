# Foreign-currency sales in the legacy charts, drop "Dealer ·" — design

Date: 2026-12-14. Status: **APPROVED** by the owner 2026-12-14.
Follows `2026-12-14-dealer-foreign-currency-face-value-design.md`.

## Intent

The headline sales charts must show all sales, ruble and foreign alike. Foreign-currency vouchers are
bought from giftery, so they exist only in the dealer DB (database 3); the legacy charts (database 2)
miss them. The owner also wants the "Dealer ·" prefix gone from every card name, since the dealer is
now the main data source and the prefix is noise.

## Owner's requests

1. Overview, "Certificate face value over time, ₽": include foreign sales.
2. Orders, "Certificate face value over time by provider, ₽": foreign sales as an "Others" series.
3. Remove "Dealer ·" from the names of all cards.
4. Orders, "Certificates sent over time": count foreign certificates too.
5. Move "Foreign-currency sales over time by currency, ₽" from Overview to Orders.
6. Name clashes after step 3 (owner's choice C): archive the legacy twins. Found already done: every
   clashing legacy card (`pca-certificate-face-value-by-day-by-client`, `pca-emails-*` legacy,
   `pca-orders-*-legacy`, ...) is `archived: true` and off the dashboard. Nothing to archive.

## Constraints

- A native question reads one database. No dblink/FDW (read-only `metabase` role, no DDL).
- Cards and dashboards are code (`cards/`, `dashboards/`, `./mbc apply`); `.state/` must be committed.

## Approaches

- **Combined series on the dashcard (picked).** A small dealer-DB card per chart returns foreign
  sales as one series per bucket; the dashcard attaches it via `series:`, with Days and Granularity
  mapped to it too. Precedent: `dc-flow-by-hour` already combines `pca-flow-by-hour` (db 2) with
  `pca-flow-by-hour-dealer` (db 3). Only feasible way.
- Rewrite the charts against the dealer DB. Rejected: loses non-dealer legacy sales (Sber, other
  partners).
- Cross-database join in Postgres. Rejected: forbidden by the read-only constraint.

## Design

### New dealer-DB cards (database 3), not shown on their own

Common: `dealer_order` COMPLETED, `face_currency <> 'RUB'`, bucketed on `completed_at` in
Europe/Moscow via `date_bin` on `granularity`, zero-filled spine over `days` — same shape as
`pca-foreign-sales-face-value-by-day`. Value in ₽ = `face_amount * quote.fx_rate / 100.0`.

- `pca-foreign-sales-face-value-by-day-total` — columns `day`, `face_value`. One series
  "Foreign currencies". For card 1.
- `pca-foreign-sales-face-value-by-day-others` — columns `day`, `provider` (constant `Others`),
  `face_value`. Matches the by-provider card's shape so it stacks as one more provider. For card 2.
- `pca-foreign-certificates-sent-by-day` — columns `hour`, `denomination` (constant
  `Foreign currencies`), `certificates` = count of orders. For card 4. Not "Other": that label
  already groups the minor ruble denominations.

### Dashcards

- `dc-certificate-face-value-by-day` (Overview): add series `...-total`, map Days/Granularity,
  stack (`stackable.stack_type: stacked`). Series: Complete buckets (RUB), Current bucket (RUB),
  Foreign currencies. The dashed trend line fits the RUB complete buckets only (cross-DB limit).
- `dc-certificate-face-value-by-day-by-provider` (Orders): add series `...-others`, map
  Days/Granularity (not Provider). "Others" in grey-distinct color after Beeline / MTS / Unknown.
- `dc-certificates-sent-by-hour` (Orders): add series `pca-foreign-certificates-sent-by-day`,
  map Days/Granularity.
- `dc-foreign-sales-face-value-by-day`: Overview row 9 → Orders, directly under the by-client chart
  (row 16, 24 × 8); Orders dashcards at row ≥ 16 shift down 8; Overview dashcards at row ≥ 17
  shift up 8.

### Renames

Drop the "Dealer · " prefix from every card `name`, from dashcard `card.title` overrides, and from
the Flow chart's "Dealer · Ordered" series title and `series_settings` keys. Includes the archived
`pca-dealer-clients-switched`. "Legacy ·" names stay. Descriptions that cite "Dealer ·
Foreign-currency sales…" follow the new name; legacy-card descriptions say foreign sales are added on
the dashboard as a separate series.

## Testing

Scenario tests in `tests/sql/` for the three new cards (zero-fill, conversion at quote rate, RUB
excluded, count = completed foreign orders); dashboard tests for series attachment, parameter
mappings and the layout move; no "Dealer ·" left in names. Then `make mbc-validate`, `./mbc diff`,
and after a deliberate `./mbc apply`, check live charts.

## Calls made by Claude (owner may override)

- One foreign series per chart, no per-currency split (that stays on the moved by-currency chart).
- One completed foreign order = one certificate sent.
- Foreign current bucket is not split out on card 1; trend line stays RUB-only.
- Window scalars ("Certificates sent", "Certificates sent face value, ₽") unchanged — not asked.
- Card keys keep their `-dealer` suffixes (keys are not shown; renaming them churns `.state/`).
