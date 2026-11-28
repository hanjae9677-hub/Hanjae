"""Exit non-zero if the runner's heartbeat is stale or the kill switch tripped.
Use from cron/monitoring:  python3 ops/healthcheck.py var/heartbeat.json 180"""
import json, sys, time
path, max_age_s = sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 180
try:
    hb = json.load(open(path))
except (OSError, ValueError) as e:
    sys.exit(f"CRITICAL: no heartbeat ({e})")
age = time.time() - hb["ts"] / 1000
if hb.get("kill"):
    sys.exit(f"CRITICAL: kill switch tripped: {hb['kill']}")
if age > max_age_s:
    sys.exit(f"CRITICAL: heartbeat {age:.0f}s old")
print(f"OK equity={hb['equity']} age={age:.0f}s ticks={hb['ticks']} errors={hb['errors']}")
