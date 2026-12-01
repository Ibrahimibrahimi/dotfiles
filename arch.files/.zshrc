# Enable Powerlevel10k instant prompt. Should stay close to the top of ~/.zshrc.
# Initialization code that may require console input (password prompts, [y/n]
# confirmations, etc.) must go above this block; everything else may go below.
if [[ -r "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh" ]]; then
  source "${XDG_CACHE_HOME:-$HOME/.cache}/p10k-instant-prompt-${(%):-%n}.zsh"
fi


export ZSH="$HOME/.oh-my-zsh"
ZSH_THEME="powerlevel10k/powerlevel10k"

plugins=(git zsh-autosuggestions zsh-syntax-highlighting)

# ---------- History ----------
HISTFILE=~/.zsh_history
HISTSIZE=10000
SAVEHIST=10000
setopt SHARE_HISTORY HIST_IGNORE_DUPS HIST_IGNORE_SPACE

# ---------- Options ----------
setopt AUTO_CD            # type a folder name to cd into it
setopt CORRECT            # suggest fixes for typos
setopt INTERACTIVE_COMMENTS

# Colors

# Catppuccin Mocha syntax highlighting
# ZSH_HIGHLIGHT_STYLES[unknown-token]='fg=#f38ba8'
# ZSH_HIGHLIGHT_STYLES[command]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[builtin]='fg=#89b4fa'
# ZSH_HIGHLIGHT_STYLES[alias]='fg=#cba6f7'
# ZSH_HIGHLIGHT_STYLES[function]='fg=#cba6f7'
# ZSH_HIGHLIGHT_STYLES[path]='fg=#cdd6f4'
# ZSH_HIGHLIGHT_STYLES[string]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[globbing]='fg=#fab387'
# ZSH_HIGHLIGHT_STYLES[history-expansion]='fg=#f9e2af'
# ZSH_HIGHLIGHT_STYLES[single-quoted-argument]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[double-quoted-argument]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[dollar-quoted-argument]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[back-quoted-argument]='fg=#a6e3a1'
# ZSH_HIGHLIGHT_STYLES[commandseparator]='fg=#cba6f7'
# ZSH_HIGHLIGHT_STYLES[redirection]='fg=#fab387'
# ZSH_HIGHLIGHT_STYLES[arg0]='fg=#a6e3a1'
#




# ---------- Completion ----------
autoload -Uz compinit && compinit
zstyle ':completion:*' menu select
zstyle ':completion:*' matcher-list 'm:{a-z}={A-Z}'   # case-insensitive
zstyle ':completion:*' list-colors "${(s.:.)LS_COLORS}"

# ---------- Keybinds ----------
bindkey -e
bindkey '^[[A' history-search-backward   # up arrow searches by typed prefix
bindkey '^[[B' history-search-forward    # down arrow
bindkey '^[[H' beginning-of-line         # Home
bindkey '^[[F' end-of-line               # End
bindkey '^[[3~' delete-char              # Delete
bindkey '^'

# Word jumping
bindkey '^[[1;5C' forward-word             # Ctrl+Right
bindkey '^[[1;5D' backward-word            # Ctrl+Left
bindkey '^[[1;3C' forward-word             # Alt+Right
bindkey '^[[1;3D' backward-word            # Alt+Left

# Editing
bindkey '^H'      backward-kill-word       # Ctrl+Backspace (many terminals)
bindkey '^[[3;5~' kill-word                # Ctrl+Delete
bindkey '^[[Z'    reverse-menu-complete    # Shift+Tab
bindkey '^[.'     insert-last-word         # Alt+. repeat last argument
bindkey '^X^E'    edit-command-line        # Edit current line in $EDITOR



# ---------- Fonctions --------
mkcd() {
  mkdir -p -- "$1" && cd -- "$1"
}


# ---------- Aliases ----------
alias ls='eza --icons --group-directories-first'
alias ll='eza -l --icons --group-directories-first'
alias la='eza -la --icons --group-directories-first'
alias lt='eza --tree --level=2 --icons'
alias cat='bat --paging=never'
alias grep='grep --color=auto'
alias ..='cd ..'
alias ...='cd ../..'
alias update='sudo pacman -Syu'
alias gclone="git clone"
alias commit="git commit -m "
alias push="git push"

# ---------- Tools ----------
# eval "$(starship init zsh)"
eval "$(zoxide init zsh)"      # use `z folder` to jump around
source <(fzf --zsh)            # Ctrl+R fuzzy history, Ctrl+T files, Alt+C dirs

# ---------- Plugins (syntax-highlighting must stay last) ----------
source /usr/share/zsh/plugins/zsh-autosuggestions/zsh-autosuggestions.zsh
source /usr/share/zsh/plugins/zsh-syntax-highlighting/zsh-syntax-highlighting.zsh

# ---------- Greeting (optional, remove if you find it slow) ----------
 source ~/powerlevel10k/powerlevel10k.zsh-theme

# To customize prompt, run `p10k configure` or edit ~/.p10k.zsh.
[[ ! -f ~/.p10k.zsh ]] || source ~/.p10k.zsh

# fast reload
alias zvim="vim ~/.zshrc"
alias zload="source ~/.zshrc && clear && echo 'Reloaded successfully'"

# basic shortcuts
alias q="exit"
alias cls="clear"

# quick transport
alias desk="cd ~/Desktop"
alias down="cd ~/Downloads"
alias docs="cd ~/Documents"
alias ..="cd .."
alias ...="cd ../../"

# easy create folder & log to it




# easy use of yt-dlp
alias dyt="yt-dlp '$1'"



# NOTE: these were imported from fedora's backup

# Autosuggestion color
ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=#6c7086'

# Useful aliases
alias lsls='eza --icons --group-directories-first'
alias llll='eza --icons -lah --group-directories-first'
alias lla='eza --icons -a --group-directories-first'
alias llt='eza --icons --tree --group-directories-first'
alias grep='grep --color=auto'
alias c='clear'
alias q='exit'
alias reload='source ~/.zshrc'

# simple & short
alias xzunzip="tar -xf"

# easy zsh edit
alias zvim="vim ~/.zshrc"
alias zload="source ~/.zshrc"



# eza
alias lsls="eza --icons"
alias sortls="eza --icons -als modified"

# Quick navigation
alias pics="cd ~/Pictures"
alias dsk="cd ~/Desktop"
alias desk="cd ~/Desktop"
alias downs="cd ~/Downloads"
alias docs="cd ~/Documents"
alias msq="cd ~/Music"


# Manage todo easly
alias todo="echo $1>> ~/idwahman/all.todo"
alias todos="cat ~/idwahman/all.todo"
alias logme="cat ~/idwahman/critical_operations_i_did.md"


alias grepcat="cat $1 | grep '$2'"

# easy calendar

# To customize prompt, run `p10k configure` or edit ~/.p10k.zsh.
[[ ! -f ~/.p10k.zsh ]] || source ~/.p10k.zsh


alias todo='echo "$1" >> ~/Desktop/todo_zsh.txt'

alias py="python"

# easy rust
alias rustme="cargo build && cargo run"
alias rustnew="cargo new $1"

alias please="sudo"
alias pleaseinstall="sudo pacman -S"
alias svp="sudo"

# hostname  finder by ip
alias hostfiner="python ~/tools/hostfinder.py"

# ai ask cli
alias askai="python ~/tools/askai.py"

# java run
alias runjava="javac $1 && java $2"


alias سودو="sudo"
alias ملغان="ls"
alias فيم="vim"
# clear
clear
