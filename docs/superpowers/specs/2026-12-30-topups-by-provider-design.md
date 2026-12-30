# Top-ups tab split by top-up provider — design

Date: 2026-12-30. Status: **APPROVED** by the owner 2026-12-30.

## Intent

Production has had a second top-up provider, Pspay, since 2026-12-28 20:01 Moscow time. SimplePay is
tried first; when it fails, the same top-up goes to Pspay. Every card on the Top-ups tab mixes the two.

Goal (owner): compare the two providers on the Top-ups tab, plus a general chart of the total amount per
day, like the one for orders, with bars split by provider.

## Non-goals

- A failover-health view (handoff rate, top-ups neither provider paid).
- Provider balances: `topup_provider` has no balance column.
- The Provider deposits section and the Provider filter: both are about phone providers (Beeline/MTS).
- A total time across failover: each provider's clock starts at its own payout row.

## Constraints

- Read-only access to the app database; cards and dashboards are code, published with `./mbc apply`.
- Commit, push and apply only with the owner's explicit permission.

## Approaches

- **Split inside each card, twin cards where colour is already taken (picked by the owner).** Both
  providers are visible at once. A new provider needs new twins.
- A "Top-up provider" filter. Smallest change, but shows one provider at a time.
- Two full sections, one per provider. Complete, but nearly doubles the cards and separates the charts.

## Definitions

- One `topup_payout` row is one provider's attempt. A failed-over top-up has one row per provider and
  counts once for each, so attempts must not be summed across providers as top-ups.
- **Passed to next provider**: status `REFUSED`, `EXHAUSTED` or `FAILED` where the same `message_id` has a
  later row (greater `id`) of another provider; also every `SUPERSEDED` row.
- Labels: `simplepay` is SimplePay, `pspay` is Pspay. Split charts show any other provider by its code.

## Design

| Card | Change |
|---|---|
| Completed top-ups over time by provider, ₽ (new) | Stacked bars, sum of `amount` of `COMPLETED` rows by `credited_at`. Full width, first on the tab. The stack total is shown on each bar. |
| Top-ups in progress, count and ₽ | Twins: four tiles in one row. |
| Top-ups created over time | Twins, attempts instead of messages. Adds the status "Passed to next provider". The money line excludes refused and passed-on attempts. |
| Top-ups in progress, aging | Twins, otherwise unchanged. |
| Top-ups by current status | Bars by provider, adds "Passed to next provider". See the window change below. |
| Completion time percentiles | One column per provider. |
| Completion time over time | p50 and p90 lines and completion bars per provider. p99 stays only in the percentiles table, to keep the chart readable. |

**Window change on "by current status".** Today it counts all rows since the first payout: about 118,000
for SimplePay against 471 for Pspay, so Pspay bars would be invisible. Finished statuses will follow the
Days filter (by `created_at`); `CREATE_RETRY`, `PENDING_POLL` and `PARKED` stay at any age, so nothing
that needs attention disappears.

**Twins.** The existing card key becomes the SimplePay card and gets SimplePay in its name; the Pspay card
is a new file with the suffix `-pspay`, like the existing `-dealer` pairs. SimplePay is on the left.

**Buckets.** All time charts keep the Days and Granularity filters and Europe/Moscow buckets.
`SPLIT` rows keep their current grouping under "In progress" on the created chart.

## Testing

SQL scenario tests: a failed-over top-up counts once in the daily amount, under the provider that paid;
its SimplePay row reads "Passed to next provider"; a parked row stays a problem; an old parked row stays in
"by current status". Dashboard test: the new cards are on the tab with their filters mapped. Then
`make mbc-validate`, `make check-english` and `./mbc diff`; after a permitted `./mbc apply`, check the
live tab.
