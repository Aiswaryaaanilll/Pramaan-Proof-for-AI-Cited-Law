import subprocess
import sys


def run(cmd: list[str]) -> None:
    print(">>", " ".join(cmd))
    subprocess.run(cmd, check=True)


def main() -> None:
    py = sys.executable
    run([py, "-m", "pip", "install", "-r", "requirements.txt"])
    run([py, "data/build_index.py", "--seed", "data/seed_cases.json", "--out", "data/index.db"])
    run([py, "-m", "verifier.run_bench"])
    run([py, "-m", "verifier.run_bench", "--split", "held"])


if __name__ == "__main__":
    main()
```[cite: 10]

7. Stage the file:
```bat
git add reproduce.py