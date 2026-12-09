"""Offline integration check against pinned JPL Horizons DE441 vectors.

Source: https://ssd.jpl.nasa.gov/api/horizons.api (retrieved 2026-12-09)
COMMAND='399', CENTER='500@10', EPHEM_TYPE='VECTORS', REF_SYSTEM='ICRF',
REF_PLANE='ECLIPTIC', VEC_CORR='NONE', VEC_TABLE='2', TIME_TYPE='TDB',
TLIST='2461383.5 2461384.5', OUT_UNITS='KM-S', CSV_FORMAT='YES'.

The fixture gives geometric Earth-center vectors relative to the Sun center
in the ecliptic of J2000.0, one day apart in TDB.
"""

import math
import unittest

from worldsim.experiments import ORBIT_MODEL, run_experiment

_START_POSITION_KM = (3.431062322500791e7, 1.433118013177507e8, -8.752986087240279e3)
_START_VELOCITY_KM_S = (-2.946583675260181e1, 6.826111421135012, -6.759157003339844e-4)
_END_POSITION_KM = (3.175957524404014e7, 1.438792510615869e8, -8.818674352087080e3)
_END_VELOCITY_KM_S = (-2.958459504622780e1, 6.308917265724634, -8.405317596125172e-4)


class HorizonsValidationTests(unittest.TestCase):
    def test_sun_earth_propagation_over_one_day(self):
        day_s = 86_400
        step_s = 60
        result = run_experiment({
            "model": ORBIT_MODEL["id"],
            "dt_s": step_s,
            "steps": day_s // step_s,
            "bodies": [
                {"id": "sun", "position_m": [0, 0, 0], "velocity_m_s": [0, 0, 0]},
                {
                    "id": "earth",
                    "position_m": [coordinate * 1000 for coordinate in _START_POSITION_KM],
                    "velocity_m_s": [component * 1000 for component in _START_VELOCITY_KM_S],
                },
            ],
        })
        last_frame = result["frames"][-1]
        self.assertEqual(last_frame["time_s"], day_s)
        sun_position, earth_position = last_frame["positions_m"]
        sun_velocity, earth_velocity = result["final_velocities_m_s"]
        heliocentric_position_km = [(e - s) / 1000 for e, s in zip(earth_position, sun_position)]
        heliocentric_velocity_km_s = [(e - s) / 1000 for e, s in zip(earth_velocity, sun_velocity)]
        # The two-body model omits the Moon, other perturbers and relativistic
        # terms. This endpoint differs by about 111 km and 2.57 m/s from DE441.
        self.assertLess(math.dist(heliocentric_position_km, _END_POSITION_KM), 120.0)
        self.assertLess(math.dist(heliocentric_velocity_km_s, _END_VELOCITY_KM_S), 0.003)
