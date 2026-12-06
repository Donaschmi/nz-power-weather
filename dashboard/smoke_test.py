"""Run the dashboard headless against the current warehouse and fail on any exception.

python dashboard/smoke_test.py
"""

from streamlit.testing.v1 import AppTest

at = AppTest.from_file("app.py", default_timeout=60).run()
assert not at.exception, at.exception
print("dashboard OK:", len(at.tabs), "tabs")
