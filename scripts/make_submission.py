"""Export the current committed tree, without Git history or untracked local files."""
from pathlib import Path
import subprocess
import tempfile
import zipfile


def main():
    root = Path(__file__).resolve().parents[1]
    if not (root / ".git").exists():
        raise SystemExit("Run in a Git checkout. An exported ZIP contains no local Git history.")
    sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=root, text=True).strip()
    if subprocess.check_output(["git", "status", "--porcelain"], cwd=root):
        print(f"Working tree has changes. Exporting only committed files at {sha}.")
    destination = root / "submission.zip"
    with tempfile.TemporaryDirectory(dir=root) as scratch:
        temp = Path(scratch) / destination.name
        subprocess.run(["git", "archive", "--format=zip", "--prefix=agentrt-submission/",
                        "--output", str(temp), sha], cwd=root, check=True)
        with zipfile.ZipFile(temp) as archive:
            for filename in archive.namelist():
                path = Path(filename)
                if (set(path.parts) & {".git", ".env", ".venv", "__pycache__", "node_modules"}
                        or path.name.endswith((".db", ".db-wal", ".db-shm", ".env.local", ".pem", ".key"))
                        or filename.startswith("agentrt-submission/results/work/")):
                    raise SystemExit(f"Unexpected private or generated file in commit: {path.name}")
            if archive.testzip() is not None:
                raise RuntimeError("Archive integrity check failed")
        temp.replace(destination)
    print(destination, sha, destination.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
