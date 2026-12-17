---
title: "Incident Response Runbook"
status: active
acl_roles: [engineering]
owner: "VP Engineering"
last_updated: 2025-12-15
---

# Incident Response Runbook

## Severity Levels

| Severity | Definition                              | Response Time |
|----------|--------------------------------------------|----------------|
| SEV1     | Full outage or data loss                     | 15 minutes       |
| SEV2     | Major feature degraded for many users        | 1 hour            |
| SEV3     | Minor feature degraded, workaround exists    | 1 business day    |
| SEV4     | Cosmetic / low impact                         | Next sprint        |

## Lifecycle

### Detection

Alerts fire from Prometheus/Grafana or are reported via `#incidents`. The on-call engineer acknowledges within the response time for the assessed severity.

### Triage

1. Assess severity using the table above.
2. Declare an incident channel for SEV1/SEV2.
3. Assign an incident commander.

### Resolution

1. Mitigate first (rollback, feature flag, scale-up); root-cause after service is restored.
2. Confirm recovery against the relevant Grafana dashboard before closing the incident.

### Postmortem

A blameless postmortem is required for every SEV1 and SEV2 within 3 business days, documenting timeline, root cause, and follow-up action items.
