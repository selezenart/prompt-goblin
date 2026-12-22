# prompt-goblin bash hook (core). `goblin init bash` prepends __GOBLIN_IDLE_S,
# __GOBLIN_PLACEMENT, __GOBLIN_GREET and __GOBLIN_REDRAW, then the (guarded) vendored bash-preexec, then this text.
# Defines nothing unless interactive, `goblin` is on PATH and bash-preexec is loaded.
# The body is one `if`, never a top-level `return`: this text is eval'ed from
# .bashrc, where `return` would abort the user's whole rc file.
# bash 3.2 safe: no ${v,,}, no declare -A, no mapfile, no negative array indexes.
if [[ $- == *i* ]] && command -v goblin >/dev/null 2>&1 \
   && [[ -n ${bash_preexec_imported:-}${__bp_imported:-} && -z ${__goblin_loaded:-} ]]; then
__goblin_loaded=1
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=bash GOBLIN_SEGMENT_PLAIN= GOBLIN_LIVE_SLEEP=off:bash
GOBLIN_SEGMENT=; __goblin_ran=; __goblin_started=; __goblin_prev=; __goblin_last=$SECONDS
__goblin_w1=; __goblin_w2=; __goblin_rmrf=; __goblin_t0=0; __goblin_idle=0; __goblin_r=; __goblin_mood=; __goblin_shown=
# This shell's terminal device, looked up once at load (never per prompt). Only a /dev path is kept.
__goblin_tty=$(command tty 2>/dev/null) || __goblin_tty=
[[ $__goblin_tty == /dev/* ]] || __goblin_tty=

# `goblin init bash` makes bash-preexec's __bp_adjust_histcontrol a no-op, so HISTCONTROL is never
# changed and a leading space still keeps secrets out of history. The price: for a command that
# was not saved, bash-preexec hands us the PREVIOUS history entry, so __goblin_preexec guards for it.
# Private scratch variable __goblin_r: the user's REPLY is never touched.

__goblin_guard_on() {                  # is a typed command possibly not saved in history?
  [[ -n ${HISTIGNORE:-} || ${HISTCONTROL:-} == *ignorespace* || ${HISTCONTROL:-} == *ignoreboth* ]]
}
__goblin_hline() {                     # __goblin_r = `history 1` (number + text), '' if none
  # one subshell (history needs it to be read into a variable); only runs when the guard is on
  __goblin_r=$(LC_ALL=C HISTTIMEFORMAT= builtin history 1 2>/dev/null)
}
__goblin_baseline() {                  # called at the very end of every prompt
  unset __goblin_hb
  if __goblin_guard_on; then __goblin_hline; __goblin_hb=$__goblin_r; fi
  return 0
}
__goblin_now_ms() {                    # no subprocess, no float math
  if [[ -n ${EPOCHREALTIME:-} ]]; then local t=${EPOCHREALTIME//[!0-9]/}; __goblin_r=$(( 10#$t / 1000 ))
  else __goblin_r=$(( SECONDS * 1000 )); fi; }   # bash < 5: 1 s resolution (documented)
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
__goblin_set() {                       # line 1 segment, line 2 plain, optional line 3 stored mood (--mood-line)
  local rest=${1#*$'\n'}; [[ $1 == *$'\n'* ]] || rest=
  GOBLIN_SEGMENT=${1%%$'\n'*}; __goblin_mood=
  if [[ $rest == *$'\n'* ]]; then __goblin_mood=${rest#*$'\n'}; rest=${rest%%$'\n'*}; fi
  GOBLIN_SEGMENT_PLAIN=$rest
}
__goblin_preexec() {
  local line=$1
  # With ignorespace/HISTIGNORE a typed command may not have been saved; then bash-preexec handed
  # us the PREVIOUS command's text. If `history 1` is the same entry (number AND text) as at the end
  # of the last prompt, or we have no such baseline (history reloaded, guard just switched on),
  # treat the command as unknown and never reuse those words. Privacy wins when in doubt.
  if __goblin_guard_on; then
    __goblin_hline
    if [[ -n $__goblin_r ]] && { [[ -z ${__goblin_hb+x} ]] || [[ $__goblin_r == "$__goblin_hb" ]]; }; then
      line=
    fi
    __goblin_hb=$__goblin_r
  fi
  __goblin_split "$line"
  # Q1b: recognised first word only (alias/keyword/function/builtin/file), else no words
  if [[ -z $__goblin_w1 ]] || ! type -t -- "$__goblin_w1" >/dev/null 2>&1; then
    __goblin_w1=; __goblin_w2=
  fi
  __goblin_ran=1; __goblin_now_ms; __goblin_t0=$__goblin_r
  __goblin_idle=$(( SECONDS - __goblin_last ))
}
__goblin_apply() {                     # placement, never duplicated
  [[ ${__GOBLIN_PLACEMENT:-default} == none ]] && return 0
  local rest=$PS1; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; PS1=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=bash --no-cmd ${__GOBLIN_REDRAW:+--mood-line} </dev/null 2>/dev/null)"
      __goblin_shown=$__goblin_mood                      # seed: the first prompt never draws
    fi
    __goblin_last=$SECONDS; __goblin_apply; return $ec; fi
  __goblin_now_ms; local ms=$(( __goblin_r - __goblin_t0 ))
  if (( ec == 127 )); then __goblin_w1=; __goblin_w2=; fi   # Q1 backstop
  ( command goblin record --exit=$ec "--w1=$__goblin_w1" "--w2=$__goblin_w2" --duration=$ms "--tty=$__goblin_tty" \
      </dev/null >/dev/null 2>&1 & )                     # subshell: no job-control message
  __goblin_set "$(command goblin prompt --shell=bash --exit=$ec "--w1=$__goblin_w1" \
      "--w2=$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle "--tty=$__goblin_tty" ${__GOBLIN_REDRAW:+--mood-line} </dev/null 2>/dev/null)"
  if [[ -n ${__GOBLIN_REDRAW-} && -n ${__goblin_mood-} && $__goblin_mood != "${__goblin_shown-}" ]]; then
    # nothing shown yet in this shell (redraw turned on, then the rc file sourced again): store, do not draw
    if [[ -n ${__goblin_shown-} && -t 1 ]]; then command goblin status --brief </dev/null 2>/dev/null || :; fi
    __goblin_shown=$__goblin_mood
  fi
  __goblin_ran=; __goblin_last=$SECONDS; __goblin_apply
  return $ec
}
preexec_functions+=(__goblin_preexec); precmd_functions+=(__goblin_precmd)
# Take the history baseline at the very end of each prompt, after the user's own PROMPT_COMMAND
# (which may reload history: `history -n`, `history -r`). bash-preexec's __bp_interactive_mode is
# the last item of PROMPT_COMMAND; wrap it. Without it, the first-prompt baseline below is used.
if [[ $(type -t __bp_interactive_mode) == function ]]; then
  __goblin_src=$(declare -f __bp_interactive_mode)
  eval "${__goblin_src/__bp_interactive_mode/__goblin_bp_im}"; unset __goblin_src
  __bp_interactive_mode() {
    if [[ ${1-} != force ]] && (( ${#FUNCNAME[*]} > 1 )); then return 0; fi
    __goblin_baseline; __goblin_bp_im force
  }
fi
__goblin_baseline
# Greeting (design-t28): once per terminal, at init time; never in precmd. Off unless `greet = true`.
if [[ -n ${__GOBLIN_GREET-} && -t 1 && -n $__goblin_tty && ${GOBLIN_GREETED_TTY-} != "$__goblin_tty" ]]; then export GOBLIN_GREETED_TTY=$__goblin_tty; command goblin status --brief --wake </dev/null 2>/dev/null || :; fi
# `goblin stop` (design-t34): bash-preexec cannot be unloaded cleanly, so our functions leave its arrays, PS1 is the user's own again,
# __bp_interactive_mode is what it was, and everything of ours is unset. bash 3.2 safe.
__goblin_unload() {
  [[ -n ${__goblin_prev-} ]] && PS1=${PS1/"$__goblin_prev"/}
  local f keep
  keep=(); for f in ${preexec_functions[@]+"${preexec_functions[@]}"}; do [[ $f == __goblin_preexec ]] || keep+=("$f"); done
  preexec_functions=(${keep[@]+"${keep[@]}"})
  keep=(); for f in ${precmd_functions[@]+"${precmd_functions[@]}"}; do [[ $f == __goblin_precmd ]] || keep+=("$f"); done
  precmd_functions=(${keep[@]+"${keep[@]}"})
  if [[ $(type -t __goblin_bp_im) == function ]]; then
    f=$(declare -f __goblin_bp_im); eval "${f/__goblin_bp_im/__bp_interactive_mode}"
  fi
  unset GOBLIN_HOOK GOBLIN_HOOK_SHELL GOBLIN_SEGMENT GOBLIN_SEGMENT_PLAIN GOBLIN_LIVE_SLEEP GOBLIN_GREETED_TTY
  for f in $(compgen -A function __goblin_); do [[ $f == __goblin_unload ]] || unset -f "$f"; done
  for f in $(compgen -A variable __goblin_) $(compgen -A variable __GOBLIN_); do unset "$f"; done
  unset -f __goblin_unload
  return 0
}
fi
