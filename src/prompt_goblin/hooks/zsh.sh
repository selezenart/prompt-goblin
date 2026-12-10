# prompt-goblin zsh hook (core). `goblin init zsh` prepends __GOBLIN_IDLE_S and
# __GOBLIN_PLACEMENT before this text. Defines nothing unless interactive and
# `goblin` is on PATH. Never runs setopt/unsetopt.
# The body is one `if`, never a top-level `return`: this text is eval'ed from
# .zshrc, where `return` would abort the user's whole rc file.
if [[ -o interactive ]] && command -v goblin >/dev/null 2>&1 && zmodload zsh/datetime 2>/dev/null; then
autoload -Uz add-zsh-hook
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=zsh GOBLIN_SEGMENT_PLAIN=
typeset -g GOBLIN_SEGMENT= __goblin_ran= __goblin_started= __goblin_w1= __goblin_w2= __goblin_rmrf=
typeset -g __goblin_t0= __goblin_idle=0 __goblin_last=$EPOCHSECONDS __goblin_prev= __goblin_asleep=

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
__goblin_set() { emulate -L zsh; GOBLIN_SEGMENT=${1%%$'\n'*}; GOBLIN_SEGMENT_PLAIN=${1#*$'\n'}; [[ $1 == *$'\n'* ]] || GOBLIN_SEGMENT_PLAIN=; }
__goblin_known() {                     # is $1 a command/alias/function/builtin/reserved word? no fork
  emulate -L zsh
  [[ -n $1 ]] || return 1
  (( ${+commands[(e)$1]} || ${+aliases[(e)$1]} || ${+functions[(e)$1]} || ${+builtins[(e)$1]} \
     || ${+galiases[(e)$1]} || ${reswords[(ie)$1]} <= $#reswords ))
}
__goblin_preexec() { emulate -L zsh; __goblin_split "$1"
                     __goblin_known "$__goblin_w1" || { __goblin_w1= __goblin_w2=; }   # Q1 (owner): unknown word -> no words
                     __goblin_ran=1; __goblin_t0=$EPOCHREALTIME
                     __goblin_idle=$(( EPOCHSECONDS - __goblin_last )); }
__goblin_apply() {                     # placement, never duplicated
  emulate -L zsh
  [[ ${__GOBLIN_PLACEMENT:-default} == none ]] && return 0
  local rest=$RPROMPT; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; RPROMPT=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  emulate -L zsh
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=zsh --no-cmd </dev/null 2>/dev/null)"
      __goblin_last=$EPOCHSECONDS; fi
    __goblin_last=$EPOCHSECONDS; __goblin_apply; return $ec; fi
  local -i ms; (( ms = (EPOCHREALTIME - __goblin_t0) * 1000 ))
  (( ec == 127 )) && __goblin_w1= __goblin_w2=           # Q1
  command goblin record --exit=$ec "--w1=$__goblin_w1" "--w2=$__goblin_w2" --duration=$ms \
      </dev/null >/dev/null 2>&1 &!
  __goblin_set "$(command goblin prompt --shell=zsh --exit=$ec "--w1=$__goblin_w1" \
      "--w2=$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle </dev/null 2>/dev/null)"
  __goblin_ran= __goblin_asleep=; __goblin_last=$EPOCHSECONDS; __goblin_apply
  return $ec
}
add-zsh-hook preexec __goblin_preexec
add-zsh-hook precmd  __goblin_precmd
# Live sleep (design 6.1): only when the user owns neither TMOUT nor TRAPALRM
# (a user `trap ... ALRM` defines TRAPALRM in zsh, so the function check covers it).
# Put the eval last in .zshrc: a TMOUT set afterwards would hit our trap.
if [[ ${__GOBLIN_IDLE_S:-} == <1-> ]] && (( ! ${+TMOUT} )) && (( ! ${+functions[TRAPALRM]} )); then
  typeset -g TMOUT=$__GOBLIN_IDLE_S
  TRAPALRM() {
    emulate -L zsh
    [[ -n $__goblin_asleep ]] && return 0                # idempotent: TMOUT re-arms every period
    __goblin_asleep=1
    local out
    out=$(command goblin prompt --shell=zsh --no-cmd --idle-s=$__GOBLIN_IDLE_S </dev/null 2>/dev/null) || return 0
    __goblin_set "$out"
    __goblin_apply
    zle && zle reset-prompt
    return 0                                             # never non-zero (would act as the signal)
  }
fi
fi
