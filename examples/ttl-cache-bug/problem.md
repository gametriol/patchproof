# Problem: Stale TTL Cache Entries Consume Capacity and Leak Past Expiry

## Symptoms
Users of `TTLCache` report two related issues in production:
1. When `clock.now()` equals `created_at + ttl_seconds` exactly, `get(key)` still returns the cached value instead of treating it as expired.
2. When expired entries remain in the cache and new keys are inserted, `put()` evicts still-valid entries to stay under `maxsize` instead of reclaiming expired slots first, and `len(cache)` continues counting expired entries.

## Expected Behavior
- An entry inserted at time `t` with `ttl_seconds` must be considered expired for all `now >= t + ttl_seconds`.
- Inserting new keys must not evict live entries while expired entries are occupying capacity.
- `len(cache)` should reflect only non-expired entries at the current clock time.
