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
  status)
    # T31: with STUB_LIVE_D set, `--live` answers with two 8-row frames (FRAME-A, FRAME-B); old stubs print nothing
    case " $* " in *" --live "*)
      if [ -n "$STUB_LIVE_D" ]; then
        printf 'pglive 20 %s\n' "$STUB_LIVE_D"
        for f in A B; do for i in 1 2 3 4 5 6 7 8; do printf '%%{\033[0m%%}FRAME-%s row%s%%{\033[K%%}\n' "$f" "$i"; done; done
      fi ;;
    esac
    ;;
esac
exit 0
