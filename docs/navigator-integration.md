# GSoC Navigator OS Integration Contract

OSS Community Sentinel owns **information discovery, change detection, and intelligence extraction**.  
GSoC Navigator OS owns **the developer's journey, skill matching, and execution decisions**.

Navigator **must never** connect directly to Sentinel's database. All integration occurs over Sentinel's versioned REST API (`/api/v1`) and optional HMAC-signed webhooks.

---

## 1. Configuration in Navigator

Configure the following environment variables in Navigator:

```env
SENTINEL_BASE_URL=http://localhost:8000/api/v1
SENTINEL_API_KEY=<optional-consumer-api-key>
SENTINEL_WEBHOOK_SECRET=<shared-hmac-secret>
```

---

## 2. Authentication

When `SENTINEL_API_KEY` is set on Sentinel, Navigator must send either:
- `X-API-Key: <SENTINEL_API_KEY>`, or
- `Authorization: Bearer <SENTINEL_API_KEY>`

---

## 3. Incremental Polling (Signals & Opportunities)

To avoid duplicate imports and re-downloading the entire dataset:

1. Store the last `updated_at` watermark timestamp in Navigator.
2. Poll `GET /api/v1/signals?updated_after=<ISO8601>&limit=50`.
3. Follow `next_cursor` (`?cursor=<next_cursor>`) until `next_cursor` is `null`.
4. Deduplicate in Navigator using `(source_id, external_item_id)` or Sentinel's `signal.id` + `source_url`.
5. Poll `GET /api/v1/opportunities?limit=50` for ranked actionable opportunities.

---

## 4. Outbound Webhooks (Push Integration)

Register Navigator's webhook receiver via:
```http
POST /api/v1/webhooks
{
  "name": "GSoC Navigator OS",
  "target_url": "https://navigator.example.org/api/integrations/sentinel/webhook",
  "event_types": [
    "signal.created",
    "signal.updated",
    "opportunity.created",
    "opportunity.updated",
    "policy.update_detected"
  ]
}
```

Sentinel signs every delivery with `X-Sentinel-Signature: t=<unix_ts>,v1=<hmac_sha256_hex>` over `<unix_ts>.<raw_body>` and includes `X-Sentinel-Delivery-Id` for idempotency.

---

## 5. Handling Downtime & Source Attribution

- Check `GET /api/v1/health` before batch syncs; if Sentinel is unreachable, Navigator continues operating on cached local state.
- Always display Sentinel's `source_url`, `organization_name`, `processing_mode` (`ai` vs `deterministic`), and `confidence` alongside any surfaced intelligence.
