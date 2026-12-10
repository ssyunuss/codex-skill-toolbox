---
name: solar-system-horizon
description: Find a Solar System object's azimuth from true north and airless altitude for a terrestrial observer, date and time using NASA/JPL Horizons.
---

# Look up a horizon direction

Resolve the body, observing site and exact local time. Use a numeric Horizons ID for ambiguous names. The live request sends the chosen coordinates, height, time and target to NASA/JPL. Use a public reference site or coordinates the user has agreed to send.

```shell
python skills/solar-system-horizon/scripts/horizon.py --target 301 --at 2026-03-20T19:00:00+00:00 --latitude 51.4779 --longitude 0 --height-m 46 --format json
```

The example uses a public Greenwich observing site and returns the Moon's position. Azimuth advances clockwise from true north. Elevation excludes atmospheric refraction. Daylight, terrain and weather affect visibility. No API key is required. A numeric UTC offset works without a time-zone package. For local civil times, install `skills/solar-system-horizon/requirements.txt` when the host lacks IANA zone data and pass e.g. `--zone Europe/London`. Ambiguous daylight-saving transitions require an explicit valid offset. A new file can be written with `--output`. [NASA/JPL Horizons API](https://ssd-api.jpl.nasa.gov/doc/horizons.html)
