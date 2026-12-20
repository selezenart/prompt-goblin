#!/bin/sh
# Stub goblin for hook tests: logs argv (one line per call), prints a fixed two-line segment.
# STUB_LOG = log file. STUB_SEGMENT / STUB_PLAIN override the output.
if [ -n "$STUB_LOG" ]; then
  printf '%s\n' "$*" >> "$STUB_LOG"
fi
case "$1" in
  prompt)
    printf '%s\n%s' "${STUB_SEGMENT:-[G:ok]}" "${STUB_PLAIN:-(o_o)}"
    case " $* " in *" --mood-line "*) printf '\n%s' "${STUB_MOOD:-ok}" ;; esac
    ;;
esac
exit 0
