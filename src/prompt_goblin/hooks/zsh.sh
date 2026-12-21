# prompt-goblin zsh hook (core). `goblin init zsh` prepends __GOBLIN_IDLE_S,
# __GOBLIN_PLACEMENT, __GOBLIN_GREET and __GOBLIN_REDRAW before this text. Defines nothing unless interactive and
# `goblin` is on PATH. Never runs setopt/unsetopt.
# The body is one `if`, never a top-level `return`: this text is eval'ed from
# .zshrc, where `return` would abort the user's whole rc file.
if [[ -o interactive ]] && command -v goblin >/dev/null 2>&1 && zmodload zsh/datetime 2>/dev/null; then
autoload -Uz add-zsh-hook
# re-load: an earlier moving greeting (if any) ends before its functions are replaced
if (( ${+functions[__goblin_lstop]} )); then __goblin_lstop none; __goblin_lrestore; fi
# re-load (`source ~/.zshrc`): the segment we put in RPROMPT earlier is still there; strip it before
# __goblin_prev is reset below, or the old faces stay for good. Nothing else in RPROMPT is touched.
if [[ -n ${__goblin_prev-} ]]; then RPROMPT=${RPROMPT/"$__goblin_prev"/}; fi
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=zsh GOBLIN_SEGMENT_PLAIN=
typeset -g GOBLIN_SEGMENT= __goblin_ran= __goblin_started= __goblin_w1= __goblin_w2= __goblin_rmrf=
typeset -g __goblin_t0= __goblin_idle=0 __goblin_last=$EPOCHSECONDS __goblin_prev= __goblin_asleep=
typeset -g __goblin_mood= __goblin_shown=
typeset -g __goblin_live= __goblin_lfd= __goblin_lpid= __goblin_lbase= __goblin_lset= __goblin_lwidth= __goblin_lsize= __goblin_llw=
typeset -ga __goblin_lf __goblin_ld

__goblin_split() {                     # $1 = typed line; no subprocess
  emulate -L zsh
  local -a w; w=(${(z)1}); local i=1 x
  while (( i <= $#w )); do x=${(Q)w[i]}
    case $x in sudo|command|env|[A-Za-z_]*=*) (( i++ ));; *) break;; esac
  done
  __goblin_w1=${${(Q)w[i]}##*/}; __goblin_w1=${__goblin_w1[1,64]}
  x=${(Q)w[i+1]}; __goblin_w2=
  [[ $__goblin_w1 == git && ( $x == commit || $x == push ) ]] && __goblin_w2=$x
  __goblin_rmrf=; [[ $__goblin_w1 == rm ]] || return 0
  local r= f= j=$i t
  while (( ++j <= $#w )); do
    t=$w[j]
    case $t in ';'|'&&'|'||'|'|'|'&'|'|&'|'&!'|'&|') break;; esac
    t=${(Q)t}
    case $t in
      --) break;;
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
  emulate -L zsh
  local rest=${1#*$'\n'}; [[ $1 == *$'\n'* ]] || rest=
  GOBLIN_SEGMENT=${1%%$'\n'*}; __goblin_mood=
  if [[ $rest == *$'\n'* ]]; then __goblin_mood=${rest#*$'\n'}; rest=${rest%%$'\n'*}; fi
  GOBLIN_SEGMENT_PLAIN=$rest
}
__goblin_known() {                     # is $1 a command/alias/function/builtin/reserved word? no fork
  emulate -L zsh
  [[ -n $1 ]] || return 1
  (( ${+commands[(e)$1]} || ${+aliases[(e)$1]} || ${+functions[(e)$1]} || ${+builtins[(e)$1]} \
     || ${+galiases[(e)$1]} || ${reswords[(ie)$1]} <= $#reswords ))
}
__goblin_preexec() { emulate -L zsh; __goblin_lstop none; __goblin_lrestore; __goblin_split "$1"
                     __goblin_known "$__goblin_w1" || { __goblin_w1= __goblin_w2=; }   # Q1 (owner): unknown word -> no words
                     __goblin_ran=1; __goblin_t0=$EPOCHREALTIME
                     __goblin_idle=$(( EPOCHSECONDS - __goblin_last )); }
__goblin_apply() {                     # placement, never duplicated
  emulate -L zsh
  [[ ${__GOBLIN_PLACEMENT:-default} == none ]] && return 0
  local rest=$RPROMPT; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; RPROMPT=$__goblin_prev$rest; }
# Moving greeting (design-t31): zsh only. The first prompt carries the frames; a `zselect` ticker in a process
# substitution wakes zle through `zle -F`, the handler swaps the frame and runs `zle reset-prompt`. Only zle
# writes to the terminal while it moves. Stop paths: line-finish, preexec, precmd (Ctrl-C), zshexit, EOF
# (deadline), resize, PROMPT changed by someone else.
__goblin_lstop() {                     # $1 = still | base | none; idempotent, safe outside zle
  emulate -L zsh
  [[ -n ${__goblin_lfd-} ]] || return 0
  local fd=$__goblin_lfd pid=${__goblin_lpid-}
  __goblin_lfd=; __goblin_lpid=
  zle -F $fd 2>/dev/null
  [[ ${2-} == eof ]] || { [[ $pid == <-> ]] && kill $pid 2>/dev/null; }
  exec {fd}<&-
  if [[ -n ${__goblin_lset-} && $PROMPT == "$__goblin_lset" ]]; then
    case ${1-} in
      still) __goblin_lset=${__goblin_lf[1]}$'\n'${__goblin_lbase-}; PROMPT=$__goblin_lset
             zle 2>/dev/null && zle reset-prompt;;
      base)  PROMPT=${__goblin_lbase-}; __goblin_lset=
             zle 2>/dev/null && zle reset-prompt;;
    esac
  elif [[ ${1-} != still ]]; then __goblin_lset=; fi
  return 0
}
__goblin_ltick() {                     # plain `zle -F` handler (not a widget: LASTWIDGET and zle's "last command" stay)
  emulate -L zsh
  local l
  [[ ${1-} == $__goblin_lfd && -n ${__goblin_lfd-} ]] || return 0
  if ! read -r -u $1 l 2>/dev/null; then __goblin_lstop still eof; return 0; fi
  if [[ $PROMPT != "$__goblin_lset" ]]; then          # someone else changed PROMPT: if only edited, drop our frame
    local old=$PROMPT; __goblin_lrestore; __goblin_lstop none
    [[ $PROMPT == "$old" ]] || zle reset-prompt
    return 0
  fi
  if [[ $COLUMNS:$LINES != "$__goblin_lsize" ]]; then
    if (( COLUMNS >= ${__goblin_lwidth:-0} )); then __goblin_lstop still; else __goblin_lstop base; fi
    return 0
  fi
  [[ $l == <-> && -n ${__goblin_lf[l]-} ]] || return 0
  [[ ${__goblin_llw-} == *(complet|menu|list-choices|expand-or|expand-word|_main_complete)* ]] && return 0
  __goblin_lset=${__goblin_lf[l]}$'\n'$__goblin_lbase; PROMPT=$__goblin_lset
  zle reset-prompt
  return 0
}
__goblin_lpre() { emulate -L zsh; __goblin_llw=${LASTWIDGET-}; }       # line-pre-redraw: the last widget a key ran (handlers do not set it)
__goblin_lrestore() {                  # PROMPT back to the user's own; our frame is also cut out of an edited PROMPT
  emulate -L zsh
  if [[ -n ${__goblin_lset-} ]]; then
    if [[ $PROMPT == "$__goblin_lset" ]]; then PROMPT=${__goblin_lbase-}
    else local fr=${__goblin_lset%$'\n'"${__goblin_lbase-}"}
      [[ $PROMPT == "$fr"$'\n'* ]] && PROMPT=${PROMPT#"$fr"$'\n'}
    fi
  fi
  __goblin_lset=
  return 0
}
__goblin_lline() { __goblin_lstop still; }            # zle line-finish
__goblin_lexit() { __goblin_lstop none; }              # zshexit: no zle
__goblin_ltimer() {                    # the ticker (a subshell): its pid, then a frame number per step until the deadline
  emulate -L zsh
  zmodload zsh/system zsh/zselect zsh/datetime 2>/dev/null || return 0
  print -r -- $sysparams[pid] || return 0
  local -a d; d=($@[2,-1]); local -i k=0 end=$(( EPOCHSECONDS + $1 ))
  while (( EPOCHSECONDS < end )); do
    zselect -t ${d[k % $#d + 1]}; (( k++ ))
    print -r -- $(( k % $#d + 1 )) || return 0
  done
  return 0
}
__goblin_linit() {                     # init time: ask for the frames; the still greeting is the fallback
  emulate -L zsh
  [[ -o promptpercent ]] && zmodload zsh/zselect zsh/system 2>/dev/null \
    && autoload -Uz add-zle-hook-widget 2>/dev/null && (( ${+functions[add-zle-hook-widget]} )) || return 1
  [[ -o multibyte && ${#${:-$'\xe2\x96\x84'}} == 1 ]] || return 1      # a locale where the half block is one column
  local out; out=$(command goblin status --brief --wake --live --cols=$COLUMNS --lines=$LINES </dev/null 2>/dev/null) || return 1
  local -a ol; ol=("${(@f)out}")
  [[ $ol[1] == pglive\ <->\ <->* ]] || return 1
  local -a h; h=(${=ol[1]}); __goblin_lwidth=$h[2]; __goblin_ld=($h[3,-1])
  (( $#ol == 1 + 8 * $#__goblin_ld )) || return 1
  __goblin_lf=(); local -i i
  for (( i = 0; i < $#__goblin_ld; i++ )); do __goblin_lf+=("${(F)ol[2+8*i,9+8*i]}"); done
  __goblin_live=1
  return 0
}
__goblin_lstart() {                    # first prompt only
  emulate -L zsh
  [[ -n ${__goblin_live-} ]] || return 0
  __goblin_live=
  zmodload zsh/zselect zsh/system 2>/dev/null || return 0
  __goblin_lbase=$PROMPT; __goblin_lset=${__goblin_lf[1]}$'\n'$__goblin_lbase; PROMPT=$__goblin_lset
  __goblin_lsize=$COLUMNS:$LINES
  local -i dl=${__GOBLIN_IDLE_S:-0}; (( dl > 0 )) || dl=600
  local fd pid
  exec {fd}< <(__goblin_ltimer $dl $__goblin_ld) || return 0
  if ! read -r -t 2 -u $fd pid 2>/dev/null || [[ $pid != <-> ]]; then exec {fd}<&-; return 0; fi
  __goblin_lfd=$fd; __goblin_lpid=$pid
  zle -F $fd __goblin_ltick
  add-zle-hook-widget line-pre-redraw __goblin_lpre
  add-zle-hook-widget line-finish __goblin_lline
  add-zsh-hook zshexit __goblin_lexit
  return 0
}
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  emulate -L zsh
  if [[ -n ${__goblin_lfd-}${__goblin_lset-} ]]; then __goblin_lstop none; __goblin_lrestore; fi   # Ctrl-C at the prompt
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=zsh --no-cmd ${__GOBLIN_REDRAW:+--mood-line} </dev/null 2>/dev/null)"
      __goblin_shown=$__goblin_mood                      # seed: the first prompt never draws
      __goblin_lstart
      __goblin_last=$EPOCHSECONDS; fi
    [[ -n $__goblin_asleep ]] || __goblin_last=$EPOCHSECONDS   # a visibly asleep goblin keeps its idle clock (snort on next command)
    __goblin_apply; return $ec; fi
  local -i ms; (( ms = (EPOCHREALTIME - __goblin_t0) * 1000 ))
  (( ec == 127 )) && __goblin_w1= __goblin_w2=           # Q1
  command goblin record --exit=$ec "--w1=$__goblin_w1" "--w2=$__goblin_w2" --duration=$ms "--tty=$TTY" \
      </dev/null >/dev/null 2>&1 &!
  __goblin_set "$(command goblin prompt --shell=zsh --exit=$ec "--w1=$__goblin_w1" \
      "--w2=$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle "--tty=$TTY" ${__GOBLIN_REDRAW:+--mood-line} </dev/null 2>/dev/null)"
  if [[ -n ${__GOBLIN_REDRAW-} && -n ${__goblin_mood-} && $__goblin_mood != "${__goblin_shown-}" ]]; then
    # nothing shown yet in this shell (redraw turned on, then the rc file sourced again): store, do not draw
    if [[ -n ${__goblin_shown-} && -t 1 ]]; then command goblin status --brief </dev/null 2>/dev/null || :; fi
    __goblin_shown=$__goblin_mood
  fi
  __goblin_ran= __goblin_asleep=; __goblin_last=$EPOCHSECONDS; __goblin_apply
  return $ec
}
add-zsh-hook preexec __goblin_preexec
add-zsh-hook precmd  __goblin_precmd
# Live sleep (design 6.1): only when the user owns neither TMOUT, TRAPALRM nor a
# `trap ... ALRM` (zsh 5.9: that does NOT define TRAPALRM, and `$(trap)` is empty
# because the subshell drops traps, so the plain `trap` listing goes through a file).
# The file lives in the user's private 0700 state folder (never shared /tmp) and is
# opened O_EXCL|O_NOFOLLOW, so a planted file/symlink/FIFO is refused, never opened.
# Init time only, never the hot path. If anything is unclear, live sleep stays off.
# Put the eval last in .zshrc: a TMOUT set afterwards would hit our trap.
__goblin_alrm_free() {
  emulate -L zsh
  typeset -g __goblin_why=
  zmodload zsh/system 2>/dev/null || { __goblin_why=no-zsh-system; return 1; }
  local d=${XDG_STATE_HOME:-$HOME/.local/state}
  [[ $d == /* ]] || d=$HOME/.local/state
  d=$d/prompt-goblin
  # zf_* builtins avoid a fork each; plain mkdir/rm stay as the fallback if the module is missing.
  zmodload -F zsh/files b:zf_mkdir b:zf_rm 2>/dev/null
  if [[ ! -e $d && ! -L $d ]]; then
    # Create only the missing folders, each 0700 (never the user's umask, never chmod an existing one).
    local -a miss; local p=${d:h}
    while [[ $p != / && ! -e $p && ! -L $p ]]; do miss=($p $miss); p=${p:h}; done
    for p in $miss $d; do
      if (( $+builtins[zf_mkdir] )); then zf_mkdir -m 700 -- $p 2>/dev/null; else command mkdir -m 700 -- $p 2>/dev/null; fi
    done
  fi
  local -a ok; ok=($d(N/f:0700:U))                       # a real dir (not a symlink), ours, mode 0700
  (( $#ok )) || { __goblin_why=state-dir; return 1; }
  local tf=$d/.alrm-probe-$$-$RANDOM fd listing rc=1
  sysopen -w -o excl,creat,nofollow -m 600 -u fd -- $tf 2>/dev/null || { __goblin_why=state-dir; return 1; }
  if trap >&$fd 2>/dev/null; then
    exec {fd}>&-
    if listing=$(<$tf) 2>/dev/null; then
      if [[ $'\n'$listing != *[[:space:]]ALRM* ]]; then rc=0; else __goblin_why=user-alrm-trap; fi
    else
      __goblin_why=probe-failed
    fi
  else
    exec {fd}>&-
    __goblin_why=user-alrm-trap
  fi
  if (( $+builtins[zf_rm] )); then zf_rm -f -- $tf 2>/dev/null; else command rm -f -- $tf 2>/dev/null; fi
  return $rc
}
__goblin_why=
# Re-load (`source ~/.zshrc`): when we installed live sleep before (marker set), decide about
# each piece on its own, then decide anew. Our TRAPALRM (its body names __goblin_asleep) always
# goes, so it never swallows a TMOUT the user set in between. TMOUT goes only while it still
# equals the marker; a different value is the user's. A `trap ... ALRM` the user added already
# replaced our TRAPALRM, and the probe below then reports off:user-alrm-trap.
if [[ -n ${__goblin_tmout_ours:-} ]]; then
  if (( ${+TMOUT} )) && [[ $TMOUT == $__goblin_tmout_ours ]]; then unset TMOUT; fi
  if (( ${+functions[TRAPALRM]} )) && [[ ${functions[TRAPALRM]} == *__goblin_asleep* ]]; then unfunction TRAPALRM 2>/dev/null; fi
fi
__goblin_tmout_ours=
if [[ ${__GOBLIN_IDLE_S:-} != <1-> ]]; then __goblin_why=no-idle
elif (( ${+TMOUT} )); then __goblin_why=user-tmout
elif (( ${+functions[TRAPALRM]} )); then __goblin_why=user-trapalrm
else __goblin_alrm_free || : ${__goblin_why:=state-dir}
fi
# Status for `goblin doctor` (a child process cannot see shell variables): on | off:<reason>.
if [[ -z $__goblin_why ]]; then export GOBLIN_LIVE_SLEEP=on; else export GOBLIN_LIVE_SLEEP=off:$__goblin_why; fi
if [[ -z $__goblin_why ]]; then
  typeset -g TMOUT=$__GOBLIN_IDLE_S
  typeset -g __goblin_tmout_ours=$__GOBLIN_IDLE_S
  TRAPALRM() {
    emulate -L zsh
    [[ -n $__goblin_asleep ]] && return 0                # idempotent: TMOUT re-arms every period
    __goblin_asleep=1
    local out
    # Fixed large idle (design 5.6): the engine alone decides, so a rounded-down
    # baked value can never fall below its threshold and hide the sleepy face.
    out=$(command goblin prompt --shell=zsh --no-cmd --idle-s=999999999 </dev/null 2>/dev/null) || return 0
    __goblin_set "$out"
    __goblin_apply
    zle && zle reset-prompt
    return 0                                             # never non-zero (would act as the signal)
  }
fi
# Greeting (design-t28): once per terminal, at init time; never in precmd. Off unless `greet = true`.
if [[ -n ${__GOBLIN_GREET-} && -t 1 && -n $TTY && ${GOBLIN_GREETED_TTY-} != "$TTY" ]]; then export GOBLIN_GREETED_TTY=$TTY
  __goblin_linit || command goblin status --brief --wake </dev/null 2>/dev/null || :
fi
fi
