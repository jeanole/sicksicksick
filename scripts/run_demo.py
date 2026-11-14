"""Run agent (mock laser) and portal together with sample data, for trying the portal out.

    python scripts/run_demo.py            then open http://127.0.0.1:8700
    users: admin / admin-demo, op / operator-demo

Everything is written to ./demo-data (deleted and rebuilt on each start).
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from laserportal.demo import main  # noqa: E402

if __name__ == "__main__":
    main()  # spawn-safe: the driver child re-imports this module without running main()
