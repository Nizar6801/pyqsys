"""MkDocs hook: adapt the chapters, written for GitHub, to the website.

- Links to files outside the documentation folder (../examples/...,
  ../notebooks/...) work on GitHub but not on the site: point them to the
  repository instead.
- ```python no-run marks examples that tests/test_docs.py must not run. The
  site's Markdown does not accept the extra word: drop it.
"""
import re

REPOSITORY = "https://github.com/Nizar6801/pyqsys/blob/main/"
_OUTSIDE = re.compile(r"\]\(\.\./([^)\s]+)\)")
_NO_RUN = re.compile(r"^(\s*```\w+) no-run\s*$", re.MULTILINE)


def on_page_markdown(markdown, **kwargs):
    markdown = _NO_RUN.sub(r"\1", markdown)
    return _OUTSIDE.sub(lambda m: "](%s%s)" % (REPOSITORY, m.group(1)), markdown)
