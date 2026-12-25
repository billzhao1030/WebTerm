# webterm 给自己开的 bash 用的启动文件（bash --rcfile）。
# 先照登录 shell 的规矩加载你自己的配置，再加几个看不见的记号，网页靠它们把输出切成一张张卡片：
#   ESC]7337;P;退出码;时间;目录;分支 BEL   回到提示符（目录和分支是 base64）
#   ESC]7337;I BEL                        提示符画完，后面是你敲的字
#   ESC]7337;C;时间;新旧;命令 BEL         开始执行。命令取自历史（base64）；历史没变时「新旧」是 same
[ -r /etc/profile ] && . /etc/profile
if [ -r ~/.bash_profile ]; then . ~/.bash_profile
elif [ -r ~/.bash_login ]; then . ~/.bash_login
elif [ -r ~/.profile ]; then . ~/.profile
else [ -r ~/.bashrc ] && . ~/.bashrc
fi

unset TMUX TMUX_PANE  # 底下的 tmux 只是引擎；在这里敲 tmux 用的还是你自己那个
export TERM_PROGRAM=webterm COLORTERM=truecolor

__wt_b64() { printf %s "$1" | base64 -w0; }

__wt_last_history() { HISTTIMEFORMAT='' history 1; }

__wt_prompt() {
  local status=$?
  history -a  # 马上写进历史文件，别的窗口按 ↑ 也找得到
  __wt_seen=$(__wt_last_history)
  printf '\e]7337;P;%s;%s;%s;%s\a' "$status" "$EPOCHREALTIME" "$(__wt_b64 "$PWD")" \
    "$(__wt_b64 "$(git symbolic-ref --short -q HEAD 2>/dev/null)")"
  return $status
}

# 排在最后：conda 之类会在自己的 PROMPT_COMMAND 里改写 PS1
__wt_mark_input() {
  case $PS1 in *'7337;I'*) ;; *) PS1+='\[\e]7337;I\a\]' ;; esac
}

__wt_start() {
  local entry command= fresh=new
  entry=$(__wt_last_history)
  # 没变 = 和上一条重复，或者空格开头故意不记。是哪种由网页看回显决定
  [[ $entry == "$__wt_seen" ]] && fresh=same
  [[ $entry =~ ^\ *[0-9]+\*?\ \ (.*)$ ]] && command=${BASH_REMATCH[1]}
  # 顺便清屏，这样切到全屏显示时画面里只有这条命令自己的东西
  printf '\e]7337;C;%s;%s;%s\a\e[H\e[2J' "$EPOCHREALTIME" "$fresh" "$(__wt_b64 "$command")"
}

PROMPT_COMMAND=(__wt_prompt "${PROMPT_COMMAND[@]}" __wt_mark_input)
PS0='$(__wt_start)'
