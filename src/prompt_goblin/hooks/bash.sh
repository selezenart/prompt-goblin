# prompt-goblin bash hook (core). `goblin init bash` prepends __GOBLIN_IDLE_S and
# __GOBLIN_PLACEMENT, then the (guarded) vendored bash-preexec, then this text.
# Defines nothing unless interactive, `goblin` is on PATH and bash-preexec is loaded.
# The body is one `if`, never a top-level `return`: this text is eval'ed from
# .bashrc, where `return` would abort the user's whole rc file.
# bash 3.2 safe: no ${v,,}, no declare -A, no mapfile, no negative array indexes.
if [[ $- == *i* ]] && command -v goblin >/dev/null 2>&1 \
   && [[ -n ${bash_preexec_imported:-}${__bp_imported:-} && -z ${__goblin_loaded:-} ]]; then
__goblin_loaded=1
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=bash GOBLIN_SEGMENT_PLAIN=
GOBLIN_SEGMENT=; __goblin_ran=; __goblin_started=; __goblin_prev=; __goblin_last=$SECONDS
__goblin_w1=; __goblin_w2=; __goblin_rmrf=; __goblin_t0=0; __goblin_idle=0; __goblin_hn=

# bash-preexec drops `ignorespace` from HISTCONTROL (when it installs, at the first
# prompt) so it can read leading-space commands. People use a leading space to keep
# secrets out of history, so the first precmd puts the user's own value back.
__goblin_hc=${HISTCONTROL-}; __goblin_hc_set=${HISTCONTROL+1}; __goblin_hc_todo=1

__goblin_histnum() {                   # REPLY = number of the last history entry ('' if none)
  local h re='^[[:space:]]*([0-9]+)'
  h=$(LC_ALL=C HISTTIMEFORMAT= builtin history 1 2>/dev/null)
  REPLY=; [[ $h =~ $re ]] && REPLY=${BASH_REMATCH[1]}
  return 0
}
__goblin_now_ms() {                    # no subprocess, no float math
  if [[ -n ${EPOCHREALTIME:-} ]]; then local t=${EPOCHREALTIME//[!0-9]/}; REPLY=$(( 10#$t / 1000 ))
  else REPLY=$(( SECONDS * 1000 )); fi; }   # bash < 5: 1 s resolution (documented)
__goblin_split() {                     # $1 = typed line; first line only; no subprocess
  local IFS=$' \t\n'; local -a w; w=()
  read -r -a w 2>/dev/null <<< "$1"
  local i=0 n=${#w[@]} x
  while (( i < n )); do x=${w[i]}
    case $x in sudo|command|env|[A-Za-z_]*=*) i=$((i+1));; *) break;; esac
  done
  x=${w[i]:-}; x=${x//[\"\']/}; x=${x#\\}; x=${x##*/}; __goblin_w1=${x:0:64}
  x=${w[i+1]:-}; x=${x//[\"\']/}; __goblin_w2=
  [[ $__goblin_w1 == git && ( $x == commit || $x == push ) ]] && __goblin_w2=$x
  __goblin_rmrf=; [[ $__goblin_w1 == rm ]] || return 0
  local r= f= j=$i t stop=
  while (( ++j < n )) && [[ -z $stop ]]; do
    t=${w[j]}
    case $t in *[\;\&\|]*) t=${t%%[;&|]*}; stop=1;; esac   # a separator ends the rm command
    t=${t//[\"\']/}
    case $t in
      ''|--) [[ $t == -- ]] && stop=1;;
      --recursive) r=1;;
      --force) f=1;;
      --*) ;;
      -*) [[ $t == *[rR]* ]] && r=1; [[ $t == *f* ]] && f=1;;
    esac
  done
  [[ -n $r && -n $f ]] && __goblin_rmrf=1
  return 0
}
__goblin_set() {
  GOBLIN_SEGMENT=${1%%$'\n'*}; GOBLIN_SEGMENT_PLAIN=${1#*$'\n'}
  [[ $1 == *$'\n'* ]] || GOBLIN_SEGMENT_PLAIN=
}
__goblin_preexec() {
  local line=$1 n hc=${HISTCONTROL:-}
  __goblin_histnum; n=$REPLY
  # The history number did not move: the typed command was not saved (leading space with
  # ignorespace, HISTIGNORE), so bash-preexec handed us the PREVIOUS command's text.
  # Treat the command as unknown, never reuse those words.
  if [[ -n $n && $n == "$__goblin_hn" ]] && [[ -n ${HISTIGNORE:-} || $hc == *ignorespace* || $hc == *ignoreboth* ]]; then
    line=
  fi
  __goblin_hn=$n
  __goblin_split "$line"
  # Q1b: recognised first word only (alias/keyword/function/builtin/file), else no words
  if [[ -z $__goblin_w1 ]] || ! type -t -- "$__goblin_w1" >/dev/null 2>&1; then
    __goblin_w1=; __goblin_w2=
  fi
  __goblin_ran=1; __goblin_now_ms; __goblin_t0=$REPLY
  __goblin_idle=$(( SECONDS - __goblin_last ))
}
__goblin_apply() {                     # placement, never duplicated
  [[ ${__GOBLIN_PLACEMENT:-default} == none ]] && return 0
  local rest=$PS1; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; PS1=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  if [[ -n $__goblin_hc_todo ]]; then                    # bash-preexec is installed now: privacy wins
    __goblin_hc_todo=
    if [[ -n $__goblin_hc_set ]]; then HISTCONTROL=$__goblin_hc; else unset HISTCONTROL; fi
    __goblin_histnum; __goblin_hn=$REPLY                 # baseline for the stale-history check
  fi
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=bash --no-cmd </dev/null 2>/dev/null)"
    fi
    __goblin_last=$SECONDS; __goblin_apply; return $ec; fi
  __goblin_now_ms; local ms=$(( REPLY - __goblin_t0 ))
  if (( ec == 127 )); then __goblin_w1=; __goblin_w2=; fi   # Q1 backstop
  ( command goblin record --exit=$ec "--w1=$__goblin_w1" "--w2=$__goblin_w2" --duration=$ms \
      </dev/null >/dev/null 2>&1 & )                     # subshell: no job-control message
  __goblin_set "$(command goblin prompt --shell=bash --exit=$ec "--w1=$__goblin_w1" \
      "--w2=$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle </dev/null 2>/dev/null)"
  __goblin_ran=; __goblin_last=$SECONDS; __goblin_apply
  return $ec
}
preexec_functions+=(__goblin_preexec); precmd_functions+=(__goblin_precmd)
fi
