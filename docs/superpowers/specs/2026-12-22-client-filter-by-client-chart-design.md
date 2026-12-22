# Client filter on the by-client face value chart — design

Date: 2026-12-22. Status: **APPROVED** by the owner 2026-12-22.

## Intent

On the Orders tab, the Client filter does nothing to "Certificate face value over time by client, ₽".
The filter was added on 2026-12-07 for the two queue-time charts only: this card has no `client`
template tag, and its dashcard maps only Days and Granularity.

Goal: picking a client shows only that client's series; an empty filter shows every client, as today.

## Non-goals

- Other Orders tab charts that ignore Client (for example "Orders over time by status").
- The archived legacy card `pca-certificate-face-value-by-day-by-client`.
- The filter's static value list: it matches all 8 ACTIVE clients in the dealer DB (checked 2026-12-22).

## Constraints

- Read-only access to the app databases; cards and dashboards are code, published with `./mbc apply`.
- Commit, push and apply only with the owner's explicit permission.

## Approaches

- **Optional clause `[[AND c.name = {{client}}]]` (picked).** Same as the two queue-time cards.
- Metabase field filter. Works, but differs from the other cards for no gain.
- Filter the final result by series label. Rejected: labels are reformatted (`Sber`, `Bulk — Sber`)
  and do not match the filter values (`sber`).

## Design

- `cards/pca-certificate-face-value-by-day-by-client-dealer.yaml`: add an optional text tag `client`
  (default null) and the clause in both branches of the `o` CTE, `dealer_order` and `dealer_pack`.
  Picking `sber` keeps `Sber` and any `Bulk — Sber` series. The description mentions the filter.
- `dashboards/pear-cider-by-erjan-solutions-automated.yaml`: map parameter `caf7031c` to the `client`
  tag on `dc-certificate-face-value-by-day-by-client-dealer`.
- A client with no sales in the window gives an empty chart, same as the queue-time cards.

## Testing

SQL scenario tests: the filter narrows orders, narrows bulk lines, and an empty filter keeps every
client. Dashboard test: the Client mapping is present. Then `make mbc-validate` and `./mbc diff`;
after a permitted `./mbc apply`, check the live chart.
