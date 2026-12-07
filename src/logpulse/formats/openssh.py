"""OpenSSH: syslog layout; the entity is the remote IP."""
from __future__ import annotations

from .base import LogFormat
from .linux import SYSLOG_RE, build

FORMAT = LogFormat("openssh", SYSLOG_RE, build, ("OpenSSH",))
