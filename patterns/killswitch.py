"""
File-flag kill switch: fail-safe arming for autonomous systems.
================================================================

Pattern extracted (and genericized) from a production autonomous trading
system. Published as part of an engineering portfolio — contains no
proprietary logic.

Design goals
------------
1. **Fail safe by default.** The dangerous capability (live execution) is
   armed only by the *presence* of a flag file. Anything that removes the
   file — an operator, a script, a full disk-restore — disarms the system
   within one processing cycle. There is no code path that arms it.

2. **Zero-deploy disarm.** Disarming requires no code change, no config
   reload, no service restart. `rm /path/to/flag` over SSH from a phone
   is a complete emergency response.

3. **Auditable arming.** Every arm/disarm transition is logged with the
   flag file's mtime, so "how long has this been armed?" is always
   answerable. (This requirement was added after an incident in which a
   leftover flag silently armed a system for ~15 days. Post-mortem lesson:
   a latent state nobody checks is not a safety mechanism.)

4. **Stale-arm protection.** An optional max age turns a forgotten flag
   into a disarmed one. Long-lived arming must be deliberately renewed.

Usage
-----
    switch = KillSwitch("/var/run/myapp/LIVE_ENABLED", max_age_hours=72)

    # inside the main loop, every cycle:
    if switch.is_armed():
        execute_live_action()
    else:
        execute_dry_run()
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass

log = logging.getLogger("killswitch")


@dataclass
class ArmStatus:
    armed: bool
    reason: str
    flag_age_hours: float | None = None


class KillSwitch:
    def __init__(self, flag_path: str, max_age_hours: float | None = None):
        """
        flag_path:      file whose PRESENCE arms the system.
        max_age_hours:  if set, a flag older than this is treated as stale
                        and the system stays disarmed until it is renewed
                        (touched or recreated deliberately).
        """
        self.flag_path = flag_path
        self.max_age_hours = max_age_hours
        self._last_state: bool | None = None  # for transition logging

    def check(self) -> ArmStatus:
        """Evaluate arming state. Call once per processing cycle."""
        if not os.path.exists(self.flag_path):
            return self._transition(False, "flag file absent")

        try:
            age_hours = (time.time() - os.path.getmtime(self.flag_path)) / 3600.0
        except OSError as exc:
            # If we can't read the flag's metadata, fail safe.
            return self._transition(False, f"flag unreadable ({exc}); failing safe")

        if self.max_age_hours is not None and age_hours > self.max_age_hours:
            return self._transition(
                False,
                f"flag stale ({age_hours:.1f}h > {self.max_age_hours}h max); "
                "renew deliberately to re-arm",
                age_hours,
            )

        return self._transition(True, f"flag present ({age_hours:.1f}h old)", age_hours)

    def is_armed(self) -> bool:
        return self.check().armed

    # ------------------------------------------------------------------

    def _transition(self, armed: bool, reason: str,
                    age_hours: float | None = None) -> ArmStatus:
        """Log arm/disarm transitions exactly once per state change."""
        if armed != self._last_state:
            level = logging.WARNING if armed else logging.INFO
            log.log(level, "kill switch %s: %s",
                    "ARMED" if armed else "DISARMED", reason)
            self._last_state = armed
        return ArmStatus(armed=armed, reason=reason, flag_age_hours=age_hours)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    demo = KillSwitch("/tmp/DEMO_LIVE_ENABLED", max_age_hours=1)
    status = demo.check()
    print(f"armed={status.armed}  reason={status.reason}")
