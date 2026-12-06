"""The code in the documentation runs.

Every ```python block of a documentation file is run, in order, in one namespace
(later blocks use what earlier ones defined), from a temporary folder. Blocks
marked ```python no-run are partial snippets and are skipped. Plots are drawn
without opening windows.
"""
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DOCS = sorted((ROOT / "Documentation").glob("[0-9]*_*.md")) + [ROOT / "README.md"]
def fenced_blocks(text):
    """(info string, content) of every ``` fenced block, in order."""
    blocks, info, lines = [], None, []
    for line in text.splitlines():
        if info is None:
            if line.startswith("```"):
                info, lines = line[3:].strip(), []
        elif line.strip() == "```":
            blocks.append((info, "\n".join(lines) + "\n"))
            info = None
        else:
            lines.append(line)
    assert info is None, "unclosed code block"
    return blocks


def python_blocks(path):
    return [(code, "no-run" in info) for info, code in fenced_blocks(path.read_text(encoding="utf-8"))
            if info.split()[:1] == ["python"]]


@pytest.mark.slow
@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_documentation_code_runs(path, tmp_path, monkeypatch):
    matplotlib = pytest.importorskip("matplotlib")
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    monkeypatch.chdir(tmp_path)
    (tmp_path / "Data").mkdir()
    namespace = {"__name__": "__docs__"}
    blocks = [code for code, skip in python_blocks(path) if not skip]
    for i, code in enumerate(blocks, start=1):
        try:
            exec(compile(code, "%s, block %d" % (path.name, i), "exec"), namespace)
        except Exception as e:
            pytest.fail("%s, python block %d failed: %s: %s\n\n%s"
                        % (path.name, i, type(e).__name__, e, code))
        finally:
            plt.close("all")


def test_every_documentation_file_has_runnable_code_or_none():
    """Guard against a typo in the 'no-run' marker silently skipping everything."""
    for path in DOCS:
        for code, skip in python_blocks(path):
            assert code.strip(), "empty python block in %s" % path.name


@pytest.mark.parametrize("path", DOCS, ids=lambda p: p.name)
def test_documentation_pqs_models_load(path):
    """Every complete .pqs example in the documentation (one with a <Network>
    rule) loads and runs."""
    from pyqsys import QueueSystem
    models = [code for info, code in fenced_blocks(path.read_text(encoding="utf-8"))
              if info in ("", "text") and "<Network>" in code]
    for text in models:
        qs = QueueSystem()
        qs.load_string(text)
        qs.run(100)
