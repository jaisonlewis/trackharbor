# ADR-0009: S7 users, devices, and pairing

- **Status:** Accepted
- **Date:** 2026-08-13
- **Phase:** S7 (basic)

## Context

Plan section S7 requires user roles, device pairing with QR codes,
expiry/revocation, and per-user state. The S0 models already had User
and Device tables; S7 adds the pairing flow and API.

## Decisions

### User roles

Roles defined in the User model (from S0):

- `admin`: full access, can generate pairing codes
- `household`: standard family member access
- `child`: restricted access (future: parental controls)
- `library_manager`: can manage library but not users
- `guest`: limited read-only access

### Device pairing flow

1. Admin generates a pairing code via `POST /api/v1/users/pairing/code`
2. Code is a 6-digit numeric string, valid for 10 minutes (configurable)
3. New device submits the code via `POST /api/v1/users/pairing/pair`
4. Server creates a user (if new) and a device record with a generated token
5. Device token is returned once (visible only at pairing time)
6. Token hash is stored; plaintext is never persisted

### Pairing code lifecycle

- Codes are single-use: once paired, the code is marked `used`
- Codes expire after `ttl_seconds` (default 600)
- Expired codes raise an error on pairing attempt
- The `pairing_codes` table records which device was paired with each code

### Device revocation

- `POST /api/v1/users/devices/{id}/revoke` marks a device as revoked
- Revoked devices' tokens are no longer accepted
- The device record is kept for audit (not deleted)

### Token storage

- Device tokens are hashed with SHA-256 before storage
- Plaintext tokens are returned only at pairing time
- Token validation compares hashes, never plaintext

## Consequences

- Pairing is secure: codes expire and are single-use
- Device tokens are never stored in plaintext
- Revocation is immediate and auditable
- Multiple devices per user are supported
- The pairing flow is simple enough for QR code display
