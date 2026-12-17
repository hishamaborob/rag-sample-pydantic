---
title: "VPN Troubleshooting Runbook"
status: active
acl_roles: [employee, engineering]
owner: "IT/Engineering"
last_updated: 2025-12-10
---

# VPN Troubleshooting Runbook

## Common Error Codes

| Error Code    | Meaning                          | First Fix                                  |
|----------------|-------------------------------------|-----------------------------------------------|
| ERR-VPN-701    | Expired client certificate           | Re-enroll device in MDM                        |
| ERR-VPN-712    | Handshake failure (MTU mismatch)     | Lower client MTU to 1400, retry connection     |
| ERR-VPN-730    | Authentication rejected              | Confirm SSO session is active, re-auth         |

## ERR-VPN-712: Handshake Failure

This is the most common ticket category from remote employees on restrictive hotel/airport networks.

### Detection

Client logs show `TLS handshake timeout` immediately followed by `ERR-VPN-712` in the connection log.

### Resolution Steps

1. Lower the client's MTU to 1400 (Settings → Network → Advanced).
2. Retry the connection.
3. If it still fails, switch the VPN protocol from UDP to TCP in client settings.
4. Escalate to on-call networking if the above does not resolve it within 15 minutes.

### Escalation

Page `#oncall-network` if ERR-VPN-712 affects more than 5 users within a 10-minute window — this usually indicates a gateway-side MTU regression rather than individual client issues.
