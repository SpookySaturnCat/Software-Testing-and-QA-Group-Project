"""Run a deliverable's tests and save the results as evidence. Used by the VS Code tasks
(Terminal > Run Task...); it can also be run directly from the Project folder:

  python tests/save_evidence.py d4   Deliverable 4 suite with coverage. Saves pytest_output_mac.txt,
                                     junit_mac.xml, results_mac.json and mac_environment.txt in
                                     tests/deliverable_4_tests/results/
  python tests/save_evidence.py d5   Every Deliverable 5 script (run_all.py, about 1 minute). Saves the
                                     per-group .json results, screenshots, run_output_mac.txt and
                                     mac_environment.txt in tests/deliverable_5_tests/evidence/

New results overwrite the files already in those folders.
"""
import os, sys, platform, subprocess, datetime

TESTS = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(TESTS)
PY = sys.executable


def environment(path, packages):
    """Write this machine's specs and package versions next to the results."""
    lines = [f"Run date: {datetime.datetime.now():%a %b %d %H:%M:%S %Y}"]
    if platform.system() == "Darwin":
        hw = subprocess.run(["system_profiler", "SPHardwareDataType"], capture_output=True, text=True).stdout
        lines += [l.strip() for l in hw.splitlines()
                  if any(k in l for k in ("Model Name", "Model Identifier", "Chip", "Total Number of Cores", "Memory"))]
        lines += subprocess.run(["sw_vers"], capture_output=True, text=True).stdout.strip().splitlines()
    else:
        lines.append(f"{platform.system()} {platform.release()} ({platform.machine()})")
    lines.append(f"Python: {platform.python_version()}")
    pip = subprocess.run([PY, "-m", "pip", "list"], capture_output=True, text=True).stdout
    lines += [l for l in pip.splitlines() if l.split(" ")[0].lower() in packages]
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def tee(cmd, cwd, log_path, env=None):
    """Run cmd, showing its output live and saving a copy to log_path."""
    with open(log_path, "w") as log:
        p = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             env={**os.environ, **(env or {})})
        for line in p.stdout:
            sys.stdout.write(line); log.write(line)
        return p.wait()


def d4():
    out = os.path.join(TESTS, "deliverable_4_tests", "results")
    os.makedirs(out, exist_ok=True)
    environment(os.path.join(out, "mac_environment.txt"), {"flask", "werkzeug", "pytest", "pytest-cov", "coverage"})
    cmd = [PY, "-m", "pytest", "-v", "-p", "no:cacheprovider", "-W", "ignore::DeprecationWarning",
           "--tb=no", "--show-capture=no", "-rN", "--cov=.", "--cov-branch", "--cov-report=term",
           f"--junitxml={os.path.join(out, 'junit_mac.xml')}", "tests"]
    tee(cmd, PROJECT, os.path.join(out, "pytest_output_mac.txt"), {"RESULTS_JSON": os.path.join(out, "results_mac.json")})
    print(f"\nSaved in {out}")


def d5():
    here = os.path.join(TESTS, "deliverable_5_tests")
    ev = os.path.join(here, "evidence")
    os.makedirs(ev, exist_ok=True)
    environment(os.path.join(ev, "mac_environment.txt"), {"flask", "werkzeug", "requests", "playwright"})
    tee([PY, "run_all.py"], here, os.path.join(ev, "run_output_mac.txt"))
    print(f"\nSaved in {ev}")


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    {"d4": d4, "d5": d5}.get(which, lambda: sys.exit(__doc__))()
