# prompt-goblin zsh hook (core). `goblin init zsh` prepends __GOBLIN_IDLE_S,
# __GOBLIN_PLACEMENT, __GOBLIN_GREET and __GOBLIN_REDRAW before this text. Defines nothing unless interactive and
# `goblin` is on PATH. Never runs setopt/unsetopt.
# The body is one `if`, never a top-level `return`: this text is eval'ed from
# .zshrc, where `return` would abort the user's whole rc file.
if [[ -o interactive ]] && command -v goblin >/dev/null 2>&1 && zmodload zsh/datetime 2>/dev/null; then
autoload -Uz add-zsh-hook
# re-load: an earlier moving goblin (if any) ends before its functions are replaced
if (( ${+functions[__goblin_lstop]} )); then __goblin_lstop none; __goblin_lrestore; fi
# T32 round 1-3 defined a TRAPINT of ours (the goblin is gone on Ctrl-C); it could end the shell. A shell that loaded that
# hook still has it: remove it now (its body names __goblin_lfinish; a user's own TRAPINT never does). Nothing of ours
# runs from a signal trap on Ctrl-C any more.
if (( ${+functions[TRAPINT]} )) && [[ ${functions[TRAPINT]} == *__goblin_lfinish* ]]; then unfunction TRAPINT 2>/dev/null; fi
# re-load (`source ~/.zshrc`): the segment we put in RPROMPT earlier is still there; strip it before
# __goblin_prev is reset below, or the old faces stay for good. Nothing else in RPROMPT is touched.
if [[ -n ${__goblin_prev-} ]]; then RPROMPT=${RPROMPT/"$__goblin_prev"/}; fi
export GOBLIN_HOOK=1 GOBLIN_HOOK_SHELL=zsh GOBLIN_SEGMENT_PLAIN=
typeset -g GOBLIN_SEGMENT= __goblin_ran= __goblin_started= __goblin_w1= __goblin_w2= __goblin_rmrf=
typeset -g __goblin_t0= __goblin_idle=0 __goblin_last=$EPOCHSECONDS __goblin_prev= __goblin_asleep=
typeset -g __goblin_mood= __goblin_badge= __goblin_t1= __goblin_t2= __goblin_have= __goblin_off= __goblin_gob= __goblin_hooked=
typeset -g __goblin_nrows=0 __goblin_lfd= __goblin_lpid= __goblin_lbase= __goblin_lset= __goblin_lsize= __goblin_llw= __goblin_fw=0
typeset -ga __goblin_lf __goblin_ld
typeset -gA __goblin_F __goblin_M
__goblin_F=(); __goblin_M=()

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
__goblin_set() {                       # lines: 1 segment, 2 plain; with --head also 3 mood, 4 badge, 5-6 status text
  emulate -L zsh
  local -a l; l=("${(@f)1}")
  GOBLIN_SEGMENT=${l[1]-}; GOBLIN_SEGMENT_PLAIN=${l[2]-}
  if (( $#l >= 6 )); then __goblin_mood=${l[3]}; __goblin_badge=${l[4]}; __goblin_t1=${l[5]}; __goblin_t2=${l[6]}; fi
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
# The goblin above every prompt (design-t32), zsh only, `redraw = true`. PROMPT gets the goblin's 8 rows in front of the
# user's own; a `zselect` ticker in a process substitution wakes zle through `zle -F`, the handler swaps the frame and
# runs `zle reset-prompt`. Only zle writes to the terminal while it moves. On Enter (line-finish)
# the prompt is redrawn without it before the command runs (transient prompt). At Ctrl-C nothing of ours runs (no signal
# trap): the next precmd deletes the old goblin's rows (__goblin_lwipe) and stops its ticker. Stop paths: line-finish,
# preexec, precmd, zshexit, EOF (deadline), resize, tall buffer, PROMPT changed by someone else.
__goblin_lstop() {                     # $1 = still | none; idempotent, safe outside zle
  emulate -L zsh
  [[ -n ${__goblin_lfd-} ]] || return 0
  local fd=$__goblin_lfd pid=${__goblin_lpid-}
  zle -F $fd 2>/dev/null                                 # the handler goes first: a Ctrl-C that cuts this function short
  __goblin_lfd=; __goblin_lpid=                          # must never leave a handler behind (it would see the end of the
                                                         # pipe again and again and the shell would spin)
  [[ ${2-} == eof ]] || { [[ $pid == <-> ]] && kill $pid 2>/dev/null; }
  exec {fd}<&-
  if [[ -n ${__goblin_lset-} && $PROMPT == "$__goblin_lset" ]]; then
    if [[ ${1-} == still ]]; then
      __goblin_lset=${__goblin_lf[1]}$'\n'${__goblin_lbase-}; PROMPT=$__goblin_lset
      zle 2>/dev/null && zle reset-prompt
    fi
  fi
  return 0
}
__goblin_lwipe() {                     # precmd, before everything else: the line was cancelled with Ctrl-C, so its goblin is still on
  local ec=$?                            # screen (no line-finish ran, PROMPT still holds the frame). Delete its 8 rows. This is a plain
  emulate -L zsh                         # print in the normal flow: no zle, no signal trap. The cursor is on the row below the line.
  [[ -n ${__goblin_lset-} && $PROMPT == "$__goblin_lset" && -z ${__goblin_ran-} && -t 1 ]] || return $ec
  [[ $COLUMNS:$LINES == "${__goblin_lsize-}" ]] || return $ec
  (( ${+functions[precmd]} || ${+functions[TRAPINT]} )) && return $ec    # may have printed first: the rows would be wrong
  local -i n=${__goblin_lrows:-0}                        # as last drawn (a tick does not see BUFFER)
  (( n > 0 && n + 8 < LINES )) || return $ec
  print -rn -- $'\e['$(( n + 8 ))$'A\r\e[8M\e['$n$'B'
  return $ec
}
__goblin_rstrip() {                    # RPROMPT back to the user's own part (our face or badge goes)
  emulate -L zsh
  [[ -n ${__goblin_prev-} ]] && RPROMPT=${RPROMPT/"$__goblin_prev"/}
  __goblin_prev=
  return 0
}
__goblin_ldrop() {                     # no goblin for the rest of this prompt: PROMPT back, small face back (a drop, not a stop)
  emulate -L zsh
  __goblin_lstop none; __goblin_lrestore; __goblin_gob=
  __goblin_apply
  zle 2>/dev/null && zle reset-prompt
  return 0
}
__goblin_ltick() {                     # plain `zle -F` handler (not a widget: LASTWIDGET and zle's "last command" stay)
  emulate -L zsh
  setopt localtraps; trap '' INT                         # a Ctrl-C that cuts this handler short leaves zle's own state broken (the goblin
                                                         # stood still for good); ignored for the length of the handler, no code runs
  local IFS=$' \t\n\0'                                   # the user's IFS must not change our word splitting or reads
  local l
  if [[ -z ${__goblin_lfd-} || ${1-} != $__goblin_lfd ]]; then
    # not our current ticker: a handler left behind by an aborted stop. Remove it, or the readable end of its pipe
    # calls us again at once and the shell spins at full speed (the frozen goblin).
    [[ ${1-} == <-> ]] && { zle -F $1 2>/dev/null; local fd=$1; exec {fd}<&-; } 2>/dev/null
    return 0
  fi
  if ! read -r -u $1 l 2>/dev/null; then __goblin_lstop still eof; return 0; fi
  [[ -n ${__goblin_asleep-} ]] && return 0               # the sleepy trap stopped the ticker: the frame stays, wait for its end
  if [[ $PROMPT != "$__goblin_lset" ]]; then          # someone else changed PROMPT: our frame goes wherever it sits
    local old=$PROMPT
    __goblin_lstop none; __goblin_lrestore; __goblin_gob=
    [[ $PROMPT == "$old" ]] && __goblin_off=1          # replaced, not edited: a theme owns PROMPT, leave it alone
    __goblin_apply
    zle reset-prompt
    return 0
  fi
  if [[ $COLUMNS:$LINES != "$__goblin_lsize" ]]; then __goblin_ldrop; return 0; fi
  [[ $l == <-> && -n ${__goblin_lf[l]-} ]] || return 0
  [[ ${__goblin_llw-} == *(complet|menu|list-choices|expand-or|expand-word|_main_complete)* ]] && return 0
  __goblin_rows $__goblin_lbase
  (( __goblin_nrows + 8 > LINES - 1 )) && { __goblin_ldrop; return 0; }       # the edit buffer grew: no room for the goblin
  __goblin_lset=${__goblin_lf[l]}$'\n'$__goblin_lbase; PROMPT=$__goblin_lset
  zle reset-prompt
  return 0
}
__goblin_rows() {                      # __goblin_nrows = screen rows of the prompt $1 plus the edit buffer (wrapped lines count)
  emulate -L zsh
  local -a pl bl; local -i n i w
  local e=${(%)${(S)1//\%\{*\%\}/}} b=${BUFFER-}${POSTDISPLAY-}      # invisible %{...%} parts are not columns
  pl=("${(@ps:\n:)e}"); bl=("${(@ps:\n:)b}")
  n=$(( $#pl - 1 ))
  for (( i = 1; i <= $#bl; i++ )); do
    w=${(m)#bl[i]}; (( i == 1 )) && w+=${(m)#pl[-1]}               # display cells: wide characters count twice
    (( n += 1 + w / (COLUMNS > 0 ? COLUMNS : 80) ))
  done
  (( $#bl )) || (( n += 1 + ${(m)#pl[-1]} / (COLUMNS > 0 ? COLUMNS : 80) ))
  __goblin_nrows=$n
}
__goblin_lpre() {                      # line-pre-redraw: the last widget a key ran (handlers do not set it); a tall buffer
  emulate -L zsh                       # (wrapped lines counted) would scroll the goblin's top out of reach: it goes
  __goblin_llw=${LASTWIDGET-}
  if [[ -n ${__goblin_lset-} && $PROMPT == "$__goblin_lset" ]]; then
    __goblin_rows $__goblin_lbase
    (( PENDING + KEYS_QUEUED_COUNT )) || __goblin_lrows=$__goblin_nrows      # zle draws only when no input waits (a paste)
    (( __goblin_nrows + 8 > LINES - 1 )) && __goblin_ldrop
  fi
  return 0
}
__goblin_lrestore() {                  # PROMPT back to the user's own; our frame is cut out of an edited or wrapped PROMPT
  emulate -L zsh
  if [[ -n ${__goblin_lset-} ]]; then
    if [[ $PROMPT == "$__goblin_lset" ]]; then PROMPT=${__goblin_lbase-}
    else local fr=${__goblin_lset%$'\n'"${__goblin_lbase-}"}
      [[ -n $fr ]] && PROMPT=${PROMPT/"$fr"$'\n'/}
    fi
  fi
  __goblin_lset=
  return 0
}
__goblin_lfinish() {                   # zle line-finish, accept-line, send-break: the transient prompt, the goblin is gone before the command
  emulate -L zsh
  __goblin_lstop none
  if [[ -n ${__goblin_lset-} ]]; then
    __goblin_lrestore
    __goblin_rstrip
    zle .reset-prompt; zle -R
  fi
  return 0
}
# Wrappers for the two ways a line ends without zle-line-finish running first (or at all): a user's own line-finish
# hook that fails stops ours, and Ctrl-G (send-break) skips the hook. Not inside a search or a menu selection: there
# the same prompt goes on, and the goblin stays. The rule: Enter must always run the user's command. So there is no
# `emulate` here (the widget underneath runs with the user's options), our own part is fenced (`always` clears a fatal
# error, `||` a failure), the arguments go on, and the widget underneath runs exactly once; a call that comes back to
# us (a reloaded rc that saved our wrapper as its "original") goes straight to the builtin.
__goblin_accept() {
  if [[ -n "${__goblin_in-}" ]]; then zle .accept-line -- "$@"; return; fi
  local __goblin_in=1
  { { [[ "${KEYMAP-}" == menuselect ]] || __goblin_lfinish; } 2>/dev/null || :; } always { TRY_BLOCK_ERROR=0; }
  if [[ -n "${widgets[__goblin_oacc]-}" ]]; then zle __goblin_oacc -- "$@"; else zle .accept-line -- "$@"; fi
}
__goblin_sbreak() {
  if [[ -n "${__goblin_in-}" ]]; then zle .send-break -- "$@"; return; fi
  local __goblin_in=1
  { { [[ "${KEYMAP-}" == isearch || "${KEYMAP-}" == menuselect ]] || __goblin_lfinish; } 2>/dev/null || :; } always { TRY_BLOCK_ERROR=0; }
  if [[ -n "${widgets[__goblin_osb]-}" ]]; then zle __goblin_osb -- "$@"; else zle .send-break -- "$@"; fi
}
__goblin_lexit() { [[ ${__goblin_lpid-} == <-> ]] && kill $__goblin_lpid 2>/dev/null; return 0; }   # zshexit (may run from a hang-up): only stop the ticker
__goblin_ltimer() {                    # the ticker (a subshell): its pid, then a frame number per step until the deadline
  emulate -L zsh
  local IFS=$' \t\n\0'                                   # the user's IFS must not change our word splitting or reads
  zmodload zsh/system zsh/zselect zsh/datetime 2>/dev/null || return 0
  print -r -- $sysparams[pid] || return 0
  local -a d; d=($@[2,-1]); local -i k=0 end=$(( EPOCHSECONDS + $1 ))
  while (( EPOCHSECONDS < end )); do
    zselect -t ${d[k % $#d + 1]}; (( k++ ))
    print -r -- $(( k % $#d + 1 )) || return 0
  done
  return 0
}
__goblin_compose() {                   # $1 = mood: the frames with the stored text, in __goblin_lf/__goblin_ld; 1 = cannot show
  emulate -L zsh
  local IFS=$' \t\n\0'                                   # the user's IFS must not change our word splitting or reads
  local m=$1
  [[ -n $m && -n ${__goblin_M[$m]-} ]] || return 1
  (( LINES >= 14 )) || return 1
  local -a h r d t; h=(${=__goblin_M[$m]})
  t=("${__goblin_t1//\%/%%}" "${__goblin_t2//\%/%%}")
  local -i w=$(( ${#__goblin_t1} > ${#__goblin_t2} ? ${#__goblin_t1} : ${#__goblin_t2} ))
  (( __goblin_fw + h[1] + w <= COLUMNS )) || return 1
  d=(${h[2,-1]}); local -a f; local -i k
  for (( k = 1; k <= $#d; k++ )); do
    [[ -n ${__goblin_F[$m:$k]-} ]] || return 1
    r=("${(@f)__goblin_F[$m:$k]}")
    (( $#r == 8 )) || return 1
    r[4]=$r[4]$t[1]; r[5]=$r[5]$t[2]
    f+=("${(F)r}")
  done
  __goblin_lf=("${f[@]}"); __goblin_ld=($d)
  return 0
}
__goblin_install() {                   # PROMPT, RPROMPT and the ticker for this prompt; 1 = no goblin here
  emulate -L zsh
  local IFS=$' \t\n\0'                                   # the user's IFS must not change our word splitting or reads
  local m=$__goblin_mood; [[ -n ${__goblin_asleep-} ]] && m=sleepy
  __goblin_compose $m || return 1
  __goblin_rows $PROMPT
  (( __goblin_nrows + 8 > LINES - 1 )) && return 1                # the prompt itself is too tall for the goblin
  __goblin_lbase=$PROMPT; __goblin_lset=${__goblin_lf[1]}$'\n'$__goblin_lbase; PROMPT=$__goblin_lset
  __goblin_lsize=$COLUMNS:$LINES; __goblin_lrows=$__goblin_nrows
  __goblin_rstrip
  __goblin_prev=${__goblin_badge:+$__goblin_badge }; RPROMPT=$__goblin_prev$RPROMPT        # the badge only, no face
  (( $#__goblin_ld > 1 )) && [[ -z ${__goblin_asleep-} ]] || return 0
  zmodload zsh/zselect zsh/system 2>/dev/null || return 0
  local -i dl=${__GOBLIN_IDLE_S:-0}; (( dl > 0 )) || dl=600
  local fd pid
  exec {fd}< <(__goblin_ltimer $dl $__goblin_ld) || return 0
  if ! read -r -t 2 -u $fd pid 2>/dev/null || [[ $pid != <-> ]]; then exec {fd}<&-; return 0; fi
  __goblin_lfd=$fd; __goblin_lpid=$pid
  zle -F $fd __goblin_ltick
  return 0
}
__goblin_place() {                     # the goblin if wanted and it fits, else the small face as before
  emulate -L zsh
  __goblin_gob=
  if [[ -n ${1-} ]] && __goblin_install; then __goblin_gob=1; else __goblin_apply; fi
  return 0
}
__goblin_lline() {                     # zle line-init: a precmd hook that ran after ours rebuilt PROMPT; a new line without a goblin
  emulate -L zsh
  [[ -n ${__goblin_gob-} && ${CONTEXT-} == start ]] || return 0      # not for PS2 lines (select, vared) either
  if [[ -n ${__goblin_lfd-} ]]; then
    [[ $PROMPT == "$__goblin_lset" ]] && return 0
    # a precmd hook that ran after ours rebuilt PROMPT: leave the theme alone for the rest of this shell
    __goblin_lstop none; __goblin_lrestore; __goblin_gob=; __goblin_off=1
    __goblin_apply; zle reset-prompt
  elif [[ -z ${__goblin_lset-} && $PROMPT == "${__goblin_lbase-}" ]]; then
    __goblin_install && zle reset-prompt
  fi
  return 0
}
__goblin_finit() {                     # init time: ask for the frames of all moods; 0 = cached, 1 = not asked, 2 = asked, nothing
  emulate -L zsh
  local IFS=$' \t\n\0'                                   # the user's IFS must not change our word splitting or reads
  # zsh/zle must be loaded: add-zle-hook-widget registers nothing without it (and it is not yet at the first precmd)
  zmodload zsh/zle zsh/zselect zsh/system zsh/parameter 2>/dev/null && autoload -Uz add-zle-hook-widget 2>/dev/null \
    && (( ${+functions[add-zle-hook-widget]} )) || return 1
  local out; out=$(command goblin status --frames ${1-} </dev/null 2>/dev/null) || return 2
  local -a ol h; ol=("${(@f)out}")
  [[ $ol[1] == pgframes\ 1\ <-> ]] || return 2
  local -A fr mo; local -i fw i=2 n k
  h=(${=ol[1]}); fw=$h[3]
  while (( i <= $#ol )); do
    h=(${=ol[i]}); n=$(( $#h - 3 ))
    [[ $h[1] == mood && $h[2] == [a-z]* && $h[3] == <-> ]] && (( n >= 1 && i + 8 * n <= $#ol )) || return 2
    mo[$h[2]]="${h[3,-1]}"
    for (( k = 1; k <= n; k++ )); do fr[$h[2]:$k]="${(F)ol[i+1+8*(k-1),i+8*k]}"; done
    (( i += 1 + 8 * n ))
  done
  (( $#mo )) || return 2
  __goblin_F=("${(@kv)fr}"); __goblin_M=("${(@kv)mo}"); __goblin_fw=$fw; __goblin_have=1
  return 0
}
__goblin_wrap() {                      # once, at the first prompt after a load: our wrapper on accept-line and send-break
  emulate -L zsh
  local w name saved fn
  local -a back
  for w in accept-line:oacc:accept send-break:osb:sbreak; do
    name=${w%%:*}; saved=__goblin_${${w#*:}%%:*}; fn=__goblin_${w##*:}
    back=(${(@k)widgets[(R)user:$fn]:#$name})            # other names that lead to our wrapper (a plugin's saved "original")
    case ${widgets[$name]-} in
      user:$fn) ;;                                       # ours already (a re-load): what we saved stays
      builtin) zle -D $saved 2>/dev/null; zle -N $name $fn;;
      user:*|completion:*)
        if (( $#back )); then zle -D $saved 2>/dev/null  # the widget on top already leads back to ours: do not wrap, do not save it
        else zle -A $name $saved && zle -N $name $fn; fi;;   # a plugin's or the user's own: keep it, call it
    esac
  done
  return 0
}
__goblin_precmd() {
  local ec=$?                                            # FIRST statement
  emulate -L zsh
  if [[ -n ${__goblin_lfd-}${__goblin_lset-} ]]; then __goblin_lstop none; __goblin_lrestore; fi   # Ctrl-C at the prompt
  # TMOUT without TRAPALRM makes zsh log out: if the trap got lost, our TMOUT goes too
  if [[ -n ${__goblin_tmout_ours-} && ${TMOUT-} == $__goblin_tmout_ours ]] && (( ! ${+functions[TRAPALRM]} )); then unset TMOUT; fi
  local want=; [[ -n ${__goblin_have-} && -z ${__goblin_off-} ]] && want=1
  if [[ -n $want && -z $__goblin_hooked ]]; then         # zle is not loaded when .zshrc runs: register from the first precmd on
    __goblin_hooked=1
    add-zle-hook-widget line-pre-redraw __goblin_lpre
    add-zle-hook-widget line-finish __goblin_lfinish
    add-zle-hook-widget line-init __goblin_lline
    add-zsh-hook zshexit __goblin_lexit
    __goblin_wrap                                        # once per load, not at every prompt: a plugin that wraps again at
                                                         # each prompt would otherwise make us save its wrapper over the user's
  fi
  local show=$want; (( ${#${(@M)jobstates:#running*}} )) && show=      # a running job that ends at the prompt makes zsh draw it again below
  if [[ -z $__goblin_ran ]]; then                        # empty Enter (or first prompt)
    if [[ -z $__goblin_started ]]; then __goblin_started=1
      __goblin_set "$(command goblin prompt --shell=zsh --no-cmd ${want:+--head} </dev/null 2>/dev/null)"
      __goblin_last=$EPOCHSECONDS; fi
    [[ -n $__goblin_asleep ]] || __goblin_last=$EPOCHSECONDS   # a visibly asleep goblin keeps its idle clock (snort on next command)
    __goblin_place $show; return $ec; fi
  local -i ms; (( ms = (EPOCHREALTIME - __goblin_t0) * 1000 ))
  (( ec == 127 )) && __goblin_w1= __goblin_w2=           # Q1
  command goblin record --exit=$ec "--w1=$__goblin_w1" "--w2=$__goblin_w2" --duration=$ms "--tty=$TTY" \
      </dev/null >/dev/null 2>&1 &!
  __goblin_set "$(command goblin prompt --shell=zsh --exit=$ec "--w1=$__goblin_w1" \
      "--w2=$__goblin_w2" ${__goblin_rmrf:+--rmrf} --idle-s=$__goblin_idle "--tty=$TTY" ${want:+--head} </dev/null 2>/dev/null)"
  __goblin_ran= __goblin_asleep=; __goblin_last=$EPOCHSECONDS; __goblin_place $show
  return $ec
}
add-zsh-hook preexec __goblin_preexec
add-zsh-hook precmd  __goblin_precmd
__goblin_first() {                     # our wipe first in precmd_functions: a hook that prints would move the cursor. In a function
  emulate -L zsh                       # with emulate, so that ksharrays at load time does not cut the array to its first element
  precmd_functions=(__goblin_lwipe ${precmd_functions:#__goblin_lwipe}) 2>/dev/null || :
}
__goblin_first
# Live sleep (design 6.1): only when the user owns neither TMOUT, TRAPALRM nor a
# `trap ... ALRM` (zsh 5.9: that does NOT define TRAPALRM, and `$(trap)` is empty
# because the subshell drops traps, so the plain `trap` listing goes through a file).
# The file lives in the user's private 0700 state folder (never shared /tmp) and is
# opened O_EXCL|O_NOFOLLOW, so a planted file/symlink/FIFO is refused, never opened.
# Init time only, never the hot path. If anything is unclear, live sleep stays off.
# Put the eval last in .zshrc: a TMOUT set afterwards would hit our trap.
__goblin_alrm_free() {                   # $1 = signal name to look for in the trap listing (default ALRM)
  emulate -L zsh
  local sig=${1:-ALRM}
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
      if [[ $'\n'$listing != *[[:space:]]${sig}* ]]; then rc=0; else __goblin_why=user-alrm-trap; fi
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
    if [[ -n ${__goblin_lset-} && $PROMPT == "$__goblin_lset" ]] && zle; then   # the goblin shows: its still "z" frame, no process
      # Only the ticker process is stopped here. `zle -F`, closing the fd and anything else that changes zle's list of
      # watched files must not run inside a signal trap (zsh's manual warns about it; it crashed the shell). The tick
      # handler sees the end of the pipe and removes itself in the normal flow (__goblin_ltick, `still`).
      [[ ${__goblin_lpid-} == <-> ]] && kill $__goblin_lpid 2>/dev/null
      if __goblin_compose sleepy; then
        __goblin_lset=${__goblin_lf[1]}$'\n'$__goblin_lbase; PROMPT=$__goblin_lset
        zle reset-prompt
      fi
      return 0
    fi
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
# `goblin stop` (design-t34): the goblin leaves this shell and leaves no trace. Runs in the normal flow (a command), never from a
# signal trap. Not the user's hooks, order or widgets; our own entries only.
__goblin_unload() {
  emulate -L zsh; unsetopt localtraps                      # with LOCAL_TRAPS zsh would put our TRAPALRM back on return
  __goblin_lstop none; __goblin_lrestore; __goblin_rstrip                   # ticker, fd, handler; PROMPT and RPROMPT the user's own
  add-zsh-hook -d precmd __goblin_precmd; add-zsh-hook -d precmd __goblin_lwipe
  add-zsh-hook -d preexec __goblin_preexec; add-zsh-hook -d zshexit __goblin_lexit
  if zmodload -e zsh/zle && autoload -Uz add-zle-hook-widget 2>/dev/null && (( ${+functions[add-zle-hook-widget]} )); then
    local h
    for h in line-pre-redraw:__goblin_lpre line-finish:__goblin_lfinish line-init:__goblin_lline; do
      add-zle-hook-widget -d ${h%%:*} ${h#*:} 2>/dev/null; zle -D ${h#*:} 2>/dev/null
    done
  fi
  local w name saved fn pass=
  for w in accept-line:oacc:accept send-break:osb:sbreak; do
    name=${w%%:*}; saved=__goblin_${${w#*:}%%:*}; fn=__goblin_${w##*:}
    if [[ ${widgets[$name]-} == user:$fn ]]; then                     # ours is on top: put back what was there
      if (( ${+widgets[$saved]} )); then zle -A $saved $name; zle -D $saved; else zle -A .$name $name; fi
    elif (( ${#${(@k)widgets[(R)user:$fn]:#$name}} == 0 )); then        # nothing leads back to us (the rc replaced the widget): clean up
      zle -D $saved 2>/dev/null
    else                                                              # a plugin wrapped on top of us: leave a plain pass-through
      pass=1
      if [[ $name == accept-line ]]; then
        functions[__goblin_accept]='if (( ${+widgets[__goblin_oacc]} )); then zle __goblin_oacc -- "$@"; else zle .accept-line -- "$@"; fi'
      else
        functions[__goblin_sbreak]='if (( ${+widgets[__goblin_osb]} )); then zle __goblin_osb -- "$@"; else zle .send-break -- "$@"; fi'
      fi
    fi
  done
  if [[ -n ${__goblin_tmout_ours-} ]]; then                           # our TMOUT and TRAPALRM, only while they are still ours
    [[ ${TMOUT-} == $__goblin_tmout_ours ]] && unset TMOUT
    (( ${+functions[TRAPALRM]} )) && [[ ${functions[TRAPALRM]} == *__goblin_asleep* ]] && unfunction TRAPALRM
  fi
  unset GOBLIN_HOOK GOBLIN_HOOK_SHELL GOBLIN_SEGMENT GOBLIN_SEGMENT_PLAIN GOBLIN_LIVE_SLEEP GOBLIN_GREETED_TTY
  local f
  for f in ${(k)functions[(I)__goblin_*]}; do
    [[ $f == __goblin_unload ]] && continue
    [[ -n $pass && ( $f == __goblin_accept || $f == __goblin_sbreak ) ]] && continue
    unfunction $f 2>/dev/null
  done
  unset -m '__goblin_*' '__GOBLIN_*'
  unfunction __goblin_unload
  return 0
}
# The moving goblin (design-t32): only zsh, only with `redraw = true`, and not with a theme that owns the prompt.
# Start of a terminal: one `status --frames` call (with --wake when the greeting is due) fetches the frames of every
# mood; the first prompt then shows the goblin. Without frames the greeting is the still one (design-t28).
__goblin_have= __goblin_off= __goblin_gob= __goblin_hooked=
typeset -g __goblin_g= __goblin_woke= __goblin_rc=0
[[ -n ${__GOBLIN_GREET-} && -t 1 && -n $TTY && ${GOBLIN_GREETED_TTY-} != "$TTY" ]] && __goblin_g=1
if [[ -n ${__GOBLIN_REDRAW-} ]]; then
  if [[ ${__GOBLIN_PLACEMENT:-default} == none ]] || (( ${+functions[_p9k_precmd]} || ${+functions[starship_precmd]} )); then __goblin_off=1
  elif [[ -o promptpercent && -o multibyte && ${#${:-$'\xe2\x96\x84'}} == 1 ]]; then   # a locale where the half block is one column
    __goblin_finit ${__goblin_g:+--wake} || __goblin_rc=$?
    [[ $__goblin_rc != 1 ]] && __goblin_woke=$__goblin_g
  fi
fi
if [[ -n $__goblin_g ]]; then export GOBLIN_GREETED_TTY=$TTY
  if [[ -n $__goblin_have ]]; then :                                      # the first prompt shows the goblin
  elif [[ -n $__goblin_woke ]]; then command goblin status --brief </dev/null 2>/dev/null || :
  else command goblin status --brief --wake </dev/null 2>/dev/null || :
  fi
fi
__goblin_g= __goblin_woke= __goblin_rc=0
fi
