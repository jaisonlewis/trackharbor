"""Replication bounded context (§13.7, Phase 12).

This package owns the replication domain: file transfer between hosts,
manifest generation, and conflict detection. Concrete transfer backends
(rsync, SFTP, S3, local copy) live in :mod:`trackharbor.replication.backends`,
while the abstract :class:`ReplicationBackend` interface remains in
:mod:`trackharbor.providers.replication`.
"""
