import glob
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main():
    files = sorted(glob.glob(os.path.join(HERE, "test_*.py")))
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    jobs = [(f, subprocess.Popen([sys.executable, f, "-v"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env))
            for f in files]
    failed = False
    for name, job in jobs:
        output = job.communicate()[0].decode("utf-8", "replace")
        print(f"===== {os.path.basename(name)}\n{output}")
        failed |= job.returncode != 0
    return int(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
