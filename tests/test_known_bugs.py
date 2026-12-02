"""Known bugs from Analysis/1_analysis.md, written as the behaviour we WANT.

Each test is marked xfail(strict=True): it is expected to fail today. When a bug is
fixed, its test starts passing, pytest reports "XPASS(strict)" as a failure, and
the xfail marker must be removed. That way a fix can't go unnoticed, and a bug
can't silently come back.
"""
# No known bug is open at the moment. Add new ones here, as strict xfail tests,
# when they are found.
