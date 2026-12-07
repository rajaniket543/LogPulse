"""macOS system log: same syslog layout as Linux, tracked separately for verification."""
from __future__ import annotations

from .base import LogFormat
from .linux import SYSLOG_RE, build

FORMAT = LogFormat("mac", SYSLOG_RE, build, ("Mac",))
