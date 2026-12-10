pass
APPROVED: the /tmp probe race (N1) is fixed: the probe uses a private 0700 state dir (symlinked, foreign-owned or non-0700 dirs are refused) and sysopen excl,nofollow, with a FIFO-plant test. 0 blocker, 0 should-fix, 3 nit carry-overs (see review.md).
