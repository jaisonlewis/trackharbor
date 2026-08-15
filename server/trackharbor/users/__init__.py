"""Users and devices subsystem: roles, pairing, and device management.

Plan phase S7 (basic). Implements:
- User roles: admin, family, guest
- Device pairing with expiry and revocation
- Per-user state and permissions
- QR pairing codes (generated server-side, validated on pairing)
"""
