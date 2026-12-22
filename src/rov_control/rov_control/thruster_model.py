"""
thruster_model.py: shared thrust <-> PWM conversion.

!!! PLACEHOLDER MODEL !!!
All numbers below are generic guesses, NOT datasheet values. Replace them with your
real thruster/ESC data (and supply voltage) when you have it. Both tam_node
(thrust -> PWM) and mock_serial_node (PWM -> thrust) use this same class, so the
two directions always agree.

Shape of the model:
    pwm_min ........ (reverse region) ... neutral-deadband | deadband | neutral+deadband ... (forward region) ... pwm_max
       -max_reverse N                          0 N         neutral 0 N                            +max_forward N
Inside the deadband the thruster produces nothing.
"""
import numpy as np


class ThrusterModel:
    def __init__(self,
                 neutral=1500,
                 deadband=25,          # us on each side of neutral with zero thrust (PLACEHOLDER)
                 pwm_min=1100,
                 pwm_max=1900,
                 max_forward=10.0,     # N at pwm_max   (PLACEHOLDER)
                 max_reverse=8.0,      # N at pwm_min   (PLACEHOLDER, reverse is usually weaker)
                 exponent=1.0,         # thrust ~ (pwm distance)^exponent; 1.0 = linear (PLACEHOLDER)
                 zero_thresh=1e-3):    # N: below this, output exactly neutral
        self.neutral = neutral
        self.deadband = deadband
        self.pwm_min = pwm_min
        self.pwm_max = pwm_max
        self.max_forward = max_forward
        self.max_reverse = max_reverse
        self.exponent = exponent
        self.zero_thresh = zero_thresh

        self.fwd_start = neutral + deadband          # first PWM that produces forward thrust
        self.rev_start = neutral - deadband          # first PWM that produces reverse thrust
        self.fwd_span = pwm_max - self.fwd_start
        self.rev_span = self.rev_start - pwm_min

    @property
    def max_thrust(self):
        """One symmetric limit for saturation: the weaker of the two directions."""
        return min(self.max_forward, self.max_reverse)

    def thrust_to_pwm(self, thrust):
        """Newtons (signed) -> PWM microseconds (int), always inside [pwm_min, pwm_max]."""
        t = np.asarray(thrust, dtype=float)
        frac_f = np.clip(t / self.max_forward, 0.0, 1.0) ** (1.0 / self.exponent)
        frac_r = np.clip(-t / self.max_reverse, 0.0, 1.0) ** (1.0 / self.exponent)
        pwm = np.where(t > self.zero_thresh, self.fwd_start + frac_f * self.fwd_span,
              np.where(t < -self.zero_thresh, self.rev_start - frac_r * self.rev_span,
                       self.neutral))
        return np.clip(np.rint(pwm), self.pwm_min, self.pwm_max).astype(int)

    def pwm_to_thrust(self, pwm):
        """PWM microseconds -> Newtons (signed). Zero inside the deadband."""
        p = np.asarray(pwm, dtype=float)
        fwd = np.clip((p - self.fwd_start) / self.fwd_span, 0.0, 1.0) ** self.exponent * self.max_forward
        rev = np.clip((self.rev_start - p) / self.rev_span, 0.0, 1.0) ** self.exponent * self.max_reverse
        return fwd - rev


def apisqueen_u2(voltage):
    """ApisQueen U2 thruster at a given supply voltage (12-16 V).

    FROM THE MANUAL:  max thrust 1.7 kgf at 16 V and 100% throttle; bidirectional ESC;
                      neutral 1.5 ms; full forward 2.0 ms; full reverse 1.0 ms.
    ESTIMATES (replace with the manual's test table, Image 4.1):
      - thrust at other voltages: brushless thrust ~ rpm^2 ~ V^2, so 12 V gives (12/16)^2 = 56% of 16 V
      - reverse thrust = forward thrust (the real table will say how much weaker it is)
      - deadband +-25 us, and the linear shape between deadband and max
    """ 
    max_16v_newtons = 1.7 * 9.81                       # 1.7 kgf -> about 16.7 N
    max_thrust = max_16v_newtons * (voltage / 16.0) ** 2
    return ThrusterModel(neutral=1500, deadband=25,
                         pwm_min=1100, pwm_max=1900,   # your chosen safe range (ESC accepts 1000-2000)
                         max_forward=max_thrust, max_reverse=max_thrust,
                         exponent=1.0)