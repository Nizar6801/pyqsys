"""Execute every notebook of this folder, and save it with its outputs.

    pip install nbclient ipykernel matplotlib
    python notebooks/run_notebooks.py            # run and save
    python notebooks/run_notebooks.py --check    # run only (CI): fail on any error
"""
import sys
from pathlib import Path

import nbformat
from nbclient import NotebookClient

HERE = Path(__file__).parent


def main():
    check = "--check" in sys.argv
    for path in sorted(HERE.glob("*.ipynb")):
        nb = nbformat.read(path, as_version=4)
        NotebookClient(nb, timeout=900, kernel_name="python3",
                       resources={"metadata": {"path": str(HERE)}}).execute()
        if not check:
            nbformat.write(nb, path)
        print("ok", path.name)


if __name__ == "__main__":
    main()
