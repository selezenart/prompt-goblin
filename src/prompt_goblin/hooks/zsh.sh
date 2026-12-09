# prompt-goblin zsh hook (core). `goblin init zsh` prepends __GOBLIN_IDLE_S and
# __GOBLIN_PLACEMENT before this text. Defines nothing unless interactive and
# `goblin` is on PATH. Never runs setopt/unsetopt.
[[ -o interactive ]] || return 0
command -v goblin >/dev/null 2>&1 || return 0
zmodload zsh/datetime 2>/dev/null || return 0
autoload -Uz add-zsh-hook
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=zsh GOBLIN_SEGMENT_PLAIN=
typeset -g GOBLIN_SEGMENT= __goblin_ran= __goblin_started= __goblin_w1= __goblin_w2= __goblin_rmrf=
typeset -g __goblin_t0= __goblin_idle=0 __goblin_last=$EPOCHSECONDS __goblin_prev= __goblin_asleep=

__goblin_split() {                     # $1 = typed line; no subprocess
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
__goblin_set() { GOBLIN_SEGMENT=${1%%$'\n'*}; GOBLIN_SEGMENT_PLAIN=${1#*$'\n'}; [[ $1 == *$'\n'* ]] || GOBLIN_SEGMENT_PLAIN=; }
__goblin_preexec() { __goblin_split "$1"; __goblin_ran=1; __goblin_t0=$EPOCHREALTIME
                     __goblin_idle=$(( EPOCHSECONDS - __goblin_last )); }
__goblin_apply() {                     # placement, never duplicated
  [[ ${__GOBLIN_PLACEMENT:-default} == none ]] && return 0
  local rest=$RPROMPT; [[ -n $__goblin_prev ]] && rest=${rest/"$__goblin_prev"/}
  __goblin_prev=${GOBLIN_SEGMENT:+$GOBLIN_SEGMENT }; RPROMPT=$__goblin_prev$rest; }
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=zsh --no-cmd </dev/null 2>/dev/null)"
      __goblin_last=$EPOCHSECONDS; fi
    __goblin_apply; return $ec; fi
  local -i ms; (( ms = (EPOCHREALTIME - __goblin_t0) * 1000 ))
  (( ec == 127 )) && __goblin_w1= __goblin_w2=           # Q1
  command goblin record --exit=$ec --w1=$__goblin_w1 --w2=$__goblin_w2 --duration=$ms \
      </dev/null >/dev/null 2>&1 &!
  __goblin_set "$(command goblin prompt --shell=zsh --exit=$ec --w1=$__goblin_w1 \
      --w2=$__goblin_w2 ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle </dev/null 2>/dev/null)"
  __goblin_ran= __goblin_asleep=; __goblin_last=$EPOCHSECONDS; __goblin_apply
  return $ec
}
add-zsh-hook preexec __goblin_preexec
add-zsh-hook precmd  __goblin_precmd
