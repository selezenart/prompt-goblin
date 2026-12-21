#!/bin/sh
# Stub goblin for hook tests: logs argv (one line per call), prints a fixed two-line segment.
# STUB_LOG = log file. STUB_SEGMENT / STUB_PLAIN override the output.
if [ -n "$STUB_LOG" ]; then
  printf '%s\n' "$*" >> "$STUB_LOG"
fi
case "$1" in
  prompt)
    printf '%s\n%s' "${STUB_SEGMENT:-[G:ok]}" "${STUB_PLAIN:-(o_o)}"
    case " $* " in *" --mood-line "*|*" --head "*) printf '\n%s' "${STUB_MOOD:-ok}" ;; esac
    # T32: --head adds the badge alone and the two status text lines (STUB_BADGE, STUB_T1, STUB_T2)
    case " $* " in *" --head "*)
      printf '\n%s\n%s\n%s' "$STUB_BADGE" "${STUB_T1:-mood      ${STUB_MOOD:-ok} (age 0)}" "${STUB_T2:-counters  commands=1 fails=0 commits=0 pets=0}" ;;
    esac
    ;;
  status)
    # T32: with STUB_FRAMES_D set, `--frames` answers with two 8-row frames (A, B) for each of the six moods,
    # durations from STUB_FRAMES_D (hundredths); old stubs print nothing. Rows 4-5 end with the 2-cell pad.
    case " $* " in *" --frames "*)
      if [ -n "$STUB_FRAMES_D" ]; then
        printf 'pgframes 1 18\n'
        for m in ok happy love sad panic sleepy; do
          printf 'mood %s %s %s\n' "$m" "${STUB_RIGHT:-0}" "$STUB_FRAMES_D"
          for f in A B; do
            for i in 1 2 3 4 5 6 7 8; do
              pad=; case $i in 4|5) pad='  ' ;; esac
              printf '%%{\033[0m%%}FRAME-%s-%s row%s%%{\033[K%%}%s\n' "$f" "$m" "$i" "$pad"
            done
          done
        done
      fi ;;
    esac
    ;;
esac
exit 0
