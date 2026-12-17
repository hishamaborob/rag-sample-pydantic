---
title: "Deployment & Change Management Policy"
policy_code: POL-ENG-115
status: active
acl_roles: [engineering]
owner: "VP Engineering"
last_updated: 2025-11-05
---

# Deployment & Change Management Policy (POL-ENG-115)

## Environments

| Environment  | Deploy Trigger         | Approval Required     |
|--------------|---------------------------|---------------------------|
| dev          | Every merge to `main`      | None                       |
| staging      | Nightly, or manual         | None                       |
| production   | Manual promotion           | 1 reviewer + passing CI    |

## Change Categories

### Standard Change

A standard change follows the normal CI pipeline and the approval table above.

### Emergency Change

An emergency change (e.g., a security hotfix or active incident mitigation) may bypass staged rollout with sign-off from the on-call engineering lead, but must be backfilled with a retroactive review ticket within 24 hours.

## Rollback

Any production deploy must have a tested rollback path before it is promoted. Deployments without an automated rollback require a documented manual rollback procedure attached to the change ticket.
