"""Evidence-only SO-101 task monitor. No motion, replay commands, or device access."""
from dataclasses import dataclass, field
from typing import Optional
import math
import numpy as np


@dataclass
class TaskProgress:
    """Consume time ordered observations. Unknown evidence never counts as success.

    'held' must be confirmed independently of joint angle (e.g. visual tracking).
    'contact' is a validated mallet/fish contact, not a wrist-angle threshold.
    """
    home: np.ndarray
    tolerance: np.ndarray
    phase: str = field(default='approach', init=False)
    strikes: int = field(default=0, init=False)
    events: list = field(default_factory=list, init=False)
    _t: Optional[float] = field(default=None, init=False)
    _clear: Optional[float] = field(default=None, init=False)
    _stable: Optional[float] = field(default=None, init=False)
    _last_hit: float = field(default=-math.inf, init=False)

    def __post_init__(self):
        self.home, self.tolerance = (np.asarray(x,float).copy() for x in (self.home,self.tolerance))
        if (self.home.shape!=(6,) or self.tolerance.shape!=(6,) or
                not np.isfinite([self.home,self.tolerance]).all() or (self.tolerance<=0).any()):
            raise ValueError('invalid home observation')

    def _record(self,t,event,phase):
        self.events.append(dict(t=t,event=event))
        self.phase=phase
        self._stable=self._clear=None

    def observe(self,t,q,*,held=None,contact=None,placed=None,aborted=False):
        q=np.asarray(q,float)
        if (q.shape!=(6,) or not np.isfinite(q).all() or not math.isfinite(t)
                or (self._t is not None and t<=self._t)):
            raise ValueError('invalid or unordered observation')
        if any(x is not None and type(x) is not bool for x in (held,contact,placed)) or type(aborted) is not bool:
            raise ValueError('evidence must be boolean or unknown')
        if self.phase in ('aborted','complete'):
            return self.phase
        if self._t is not None and t-self._t>.15:
            self._clear=self._stable=None
        self._t=t
        if aborted:
            self._record(t,'abort','aborted')
        elif self.phase=='approach':
            if held is True:
                if self._stable is None:
                    self._stable=t
                if t-self._stable>=.10:
                    self._record(t,'grasp','strike')
            else:
                self._stable=None
        elif self.phase in ('strike','place'):
            if self.phase=='place' and placed is True and held is False and contact is False:
                self._record(t,'placed','return')
            elif held is False:
                self._record(t,'lost_grasp','aborted')
            elif held is not True or contact is None:
                self._clear=None
            elif contact is False:
                if self._clear is None:
                    self._clear=t
            else:
                if self._clear is not None and t-self._clear>=.06 and t-self._last_hit>=.15:
                    self.strikes+=1
                    self._last_hit=t
                    if self.strikes>3:
                        self._record(t,'extra_hit','aborted')
                    else:
                        self._record(t,'hit','place' if self.strikes==3 else 'strike')
                self._clear=None
        elif self.phase=='return':
            if held is False and placed is True and np.all(abs(q-self.home)<=self.tolerance):
                if self._stable is None:
                    self._stable=t
                if t-self._stable>=.5:
                    self._record(t,'home','complete')
            else:
                self._stable=None
        return self.phase
