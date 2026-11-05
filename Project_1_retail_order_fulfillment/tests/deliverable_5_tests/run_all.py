"""Runs every Deliverable 5 nonfunctional test group in order. Results print to the screen
and are saved as JSON (and screenshots) in the evidence folder next to this file."""
import subprocess, sys, os
HERE = os.path.dirname(os.path.abspath(__file__))
for script in ["nf_security.py", "nf_reliability.py", "nf_race_cart.py", "nf_performance.py",
               "nf_accessibility_usability.py", "nf_shot_forged.py"]:
    print(f"\n===== {script} =====", flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, script)], cwd=HERE)
