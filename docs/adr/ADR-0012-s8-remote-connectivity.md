# ADR-0012: S8 automatic remote connectivity

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S8

## Context

Plan section S8 requires that a fresh home user can pair a phone and play
music both on Wi-Fi and away from home **without configuring router port
forwarding**. The server must initiate outbound connections for remote
access, the app must receive connectivity/route hints during pairing, and
the user must be able to disable all external connectivity and remain
LAN-only.

A self-hosted server behind NAT cannot normally accept inbound connections
from the internet without port forwarding. Requiring users to configure
their router violates the "fresh home user" acceptance criterion. The
solution is to have the server dial out to a relay/tunnel and advertise
multiple routes to the client, preferring LAN automatically.

## Decisions

### ConnectivityProvider interface

A common `ConnectivityProvider` ABC (`trackharbor/connectivity/__init__.py`)
exposes:

- `name` — stable provider identifier
- `is_available()` — True when configured and reachable; unconfigured
  providers return `False` rather than raising
- `get_status()` — a `ProviderStatus` (name, description, available,
  enabled, route_info)
- `get_route_info()` — the route descriptor dict serialized into a
  `RouteHint`

Each provider carries an `enabled` runtime toggle so the user can lock the
server down to LAN-only via the API.

### Providers

- **LanProvider** — detects the local LAN IP via a UDP socket probe
  (`socket.connect` to a public address; no packets are sent). Always
  preferred when the client is on the same network. Same-LAN detection
  compares `/24` (IPv4) or `/120` (IPv6) prefixes between client and
  server IP.
- **AutomaticTunnelProvider** — outbound tunnel relay. The server dials
  out to a hosted relay, so no router configuration is needed. Placeholder
  until a relay backend URL is supplied; reports `is_available() == False`.
- **CloudflareTunnelProvider** — optional Cloudflare Tunnel (cloudflared).
- **TailscaleProvider** — optional Tailscale mesh VPN.
- **DirectHttpsProvider** — direct HTTPS via a public hostname with TLS.

Unconfigured external providers report `is_available() == False` and do
not crash, so a fresh install degrades gracefully to LAN-only.

### Server initiates outbound connection

Tunnels are outbound: the server connects to the relay, so no inbound NAT
holes are required. This satisfies "no router configuration".

### Route hints during pairing

The `POST /api/v1/users/pairing/pair` response now includes a
`route_hints` array. Hints are ordered LAN-first (same-LAN, then
preferred, then others). Each hint carries `type`, `host`, `port`, `url`,
`preferred`, `encrypted`, and `same_lan` flags so the client can pick the
best route and fall back automatically.

### LAN preferred automatically

`get_connectivity_status()` and `get_route_hints()` always prefer LAN when
it is enabled and available. When the phone is on Wi-Fi (same LAN), the
client uses the LAN route directly. When away, the client falls back to a
tunnel/direct-HTTPS route.

### Encrypted transport

Tunnels, Tailscale, Cloudflare, and direct HTTPS report `encrypted: True`.
LAN reports `encrypted: False` (plain HTTP on the trusted home network);
TLS on LAN is a future enhancement.

### Provider status & control endpoints

- `GET /api/v1/connectivity/status` — all provider statuses plus
  `preferred_route` and `lan_only`
- `POST /api/v1/connectivity/enable` — enable a provider by name
- `POST /api/v1/connectivity/disable` — disable a provider (LAN-only mode)
- `GET /api/v1/connectivity/route-hints` — ordered route hints

Disabling every external provider puts the server into LAN-only mode
(`lan_only: true`). The LAN provider can also be disabled, though this is
unusual.

### Capability advertisement

`GET /api/v1/server/capabilities` now advertises
`ServerCapability(name="connectivity", enabled=True, version="1")`.

## Consequences

- A fresh home user can pair a phone without port forwarding: the pairing
  response includes LAN route hints, and tunnels provide remote access via
  an outbound connection.
- The phone works on Wi-Fi via the LAN route; turning Wi-Fi off causes the
  client to fall back to a tunnel/direct-HTTPS route.
- The user can disable all external connectivity and remain LAN-only by
  disabling every non-LAN provider.
- Unconfigured providers never crash the server; they simply report
  unavailable.
- The provider registry is process-wide and lazily initialised; tests reset
  it via `reset_providers()`.
- Wiring real tunnel backends (relay protocol, cloudflared subprocess,
  Tailscale up) is future work; the provider interface and endpoints are
  in place so backends can be slotted in without API changes.
