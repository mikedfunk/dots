#!/usr/bin/env zsh
# vim: set foldmethod=marker ft=zsh:

# https://unix.stackexchange.com/a/608921
# export GPG_TTY=$(tty)
export GPG_TTY=$TTY

export XDG_RUNTIME_DIR="$TMPDIR"
export XDG_CONFIG_HOME="$HOME"/.config
export XDG_DATA_HOME="$HOME"/.local/share
export XDG_STATE_HOME="$HOME"/.local/state
export XDG_CACHE_HOME="$HOME"/.cache
export XDG_BIN_DIR="$HOME"/.local/bin

# p10k instant prompt (must be first) {{{
# Enable Powerlevel10k instant prompt. Should stay close to the top of ~/.zshrc.
# Initialization code that may require console input (password prompts, [y/n]
# confirmations, etc.) must go above this block, everything else may go below.
# Enable Powerlevel10k instant prompt. Should stay close to the top of ~/.zshrc.
# Initialization code that may require console input (password prompts, [y/n]
# confirmations, etc.) must go above this block; everything else may go below.

# P10k is installed as a ZSH plugin.
[[ -r "$XDG_CACHE_HOME/p10k-instant-prompt-${(%):-%n}.zsh" ]] && \
  source "$XDG_CACHE_HOME/p10k-instant-prompt-${(%):-%n}.zsh"
# }}}

# Paths {{{

# set up homebrew env vars and paths
if [ "$(uname -s)" = "Darwin" ]; then
    eval "$(/opt/homebrew/bin/brew shellenv 2>/dev/null)"
else
    eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv)"
fi

# when CDing from anywhere, this will add the configured path to the
# completions always. Why would I want to do this ever? It just looks like a
# bug and gets in the way.
# cdpath=(
#   $HOME/Code
#   $cdpath
# )

# de-dupe these paths
typeset -U path fpath manpath

export fpath=(
  $HOME/.docker/completions
  # OpenSpec shell completions configuration
  $HOME/.zsh/completions
  ${fpath:-}
)

# https://github.com/denisidoro/navi
# export navipath=(
#   $HOME/.navi
#   ${navipath:-}
# )

# export infopath=(
#   $(brew --prefix)/share/info
#   /usr/share/info
#   ${infopath:-}
# )

# export manpath=(
#   $(brew --prefix)/share/man
#   /usr/share/man
#   ${manpath:-}
# )

# Go module cache under XDG (otherwise ~/go). mise sets GOROOT and GOBIN, not GOPATH.
export GOPATH="$XDG_DATA_HOME"/go

export path=(
  # the version the Brewfile installs. Not `$(brew --prefix ...)`: that spawns brew (over a second) on every shell start
  $HOMEBREW_PREFIX/opt/mysql-client@8.0/bin
  # $(brew --prefix git)/share/git-core/contrib/git-jump
  # kubectl plugin manager (plugins will be installed to this bin)
  # "${KREW_ROOT:-$HOME/.krew}"/bin
  # $HOME/.yarn/bin
  $HOME/.docker/bin
  # docker labs k8s toolkit, mise, claude code, self-updated tools
  $HOME/.local/bin
  $HOME/.local/share/mise/shims
  # to install groovy-language-server
  # $(brew --prefix openjdk@17)/bin
  # my own scripts
  $HOME/.bin
  # global ruby gems
  $HOME/bin
  # global python pip packages (also lazyman)
  # $(python -m site --user-base)/bin
  # $HOME/.emacs.d/bin
  # /Applications/Docker.app/Contents/Resources/bin
  # homebrew doesn't like to link curl
  # $(brew --prefix)/opt/curl/bin
  # rust cargo packages
  $HOME/.cargo/bin
  # golang packages: no entry needed. mise sets GOBIN to its own go bin dir (already on the path), so
  # `go install` lands there. GOPATH is only here to keep the module cache under XDG.
  # $HOME/go/bin
  # golang executables
  # $(brew --prefix)/opt/go/libexec/bin
  # $HOME/.composer/vendor/bin
  # $([ -f $HOME/.asdf/shims/gem ] && $HOME/.asdf/shims/gem env home)
  # /usr/{bin,sbin}
  # /{bin,sbin}
  # $(brew --prefix)/opt/icu4c/{bin,sbin}
  # add gnu coreutils before path... this seems a bit heavy-handed :/
  # $(brew --prefix)/opt/coreutils/libexec/gnubin
  $HOME/.spicetify
  ${path:-}
)
# }}}

# zsh {{{

# https://github.com/mattmc3/ez-compinit?tab=readme-ov-file#how-do-i-customize-it
# cache completion sources
# DON'T FORGET if you add a completion source to comment this out or it won't show up for a day!!
# NOTE: cache file is at ${XDG_CACHE_HOME:-$HOME/.cache}/zsh/zcompdump by default (and I don't currently change it)
# zstyle ':plugin:ez-compinit' 'use-cache' 'yes'
# }}}

# zinit (installs if missing) {{{
ZINIT_HOME="$XDG_DATA_HOME"/zinit/zinit.git
[ ! -d $ZINIT_HOME ] && mkdir -p "$(dirname $ZINIT_HOME)"
[ ! -d $ZINIT_HOME/.git ] && git clone https://github.com/zdharma-continuum/zinit.git "$ZINIT_HOME"
source "${ZINIT_HOME}/zinit.zsh"

autoload -Uz compinit
compinit

zinit wait lucid depth"1" light-mode for \
    Aloxaf/fzf-tab \
    atinit"zicompinit; zicdreplay" zdharma-continuum/fast-syntax-highlighting \
    atload"_zsh_autosuggest_start" zsh-users/zsh-autosuggestions \
    blockf atpull'zinit creinstall -q .' zsh-users/zsh-completions \
    mfaerevaag/wd

zinit depth"1" light-mode for \
    OMZP::vi-mode \
    romkatv/powerlevel10k \
    mroth/evalcache
# }}}

# source additional files and env vars {{{

source "$HOME"/.p10k.zsh 2>/dev/null

# xdg-ninja (move configs to proper locations) {{{

export AKAMAI_CLI_HOME="$XDG_CONFIG_HOME"/akamai
export AKAMAI_EDGERC="$XDG_CONFIG_HOME"/akamai/.edgerc
export AWS_CONFIG_FILE="$XDG_CONFIG_HOME"/aws/config
export AWS_ECR_CACHE_DIR="$XDG_CACHE_HOME"/aws/ecr
export BUNDLE_USER_CACHE="$XDG_CACHE_HOME"/bundle
export BUNDLE_USER_CONFIG="$XDG_CONFIG_HOME"/bundle
export BUNDLE_USER_PLUGIN="$XDG_DATA_HOME"/bundle
export GEM_HOME="$XDG_DATA_HOME"/gem
export GEM_SPEC_CACHE="$XDG_CACHE_HOME"/gem
export GNUPGHOME="$XDG_DATA_HOME"/gnupg
export GRADLE_USER_HOME="$XDG_DATA_HOME"/gradle
export HISTFILE="$XDG_STATE_HOME"/zsh/history
export HOMEBREW_BUNDLE_FILE="$XDG_CONFIG_HOME"/homebrew/Brewfile
export INPUTRC="$XDG_CONFIG_HOME"/readline/inputrc
export KUBECACHEDIR="$XDG_CACHE_HOME"/kube/cache
export KUBECONFIG="$XDG_CONFIG_HOME"/kube/config
export LESSHISTFILE="$XDG_CACHE_HOME"/less/history
export MYCLI_HISTFILE="$XDG_DATA_HOME"/mycli/history
export MYSQL_HISTFILE="$XDG_DATA_HOME"/mysql_history
export NODE_REPL_HISTORY="$XDG_DATA_HOME"/node_repl_history
export PARALLEL_HOME="$XDG_CONFIG_HOME"/parallel
export PSPG_CONF="$XDG_CONFIG_HOME"/pspg/.pspgconf
export SCREENRC="$XDG_CONFIG_HOME"/screen/screenrc
export SOLARGRAPH_CACHE="$XDG_CACHE_HOME"/solargraph
export TERMINFO_DIRS="$XDG_DATA_HOME"/terminfo:/usr/share/terminfo:/Applications/Ghostty.app/Contents/Resources/terminfo # last entry: lets xterm-ghostty resolve (Ghostty sets TERMINFO, but the line above overrides it)
export TERMINFO="$XDG_DATA_HOME"/terminfo
export TMUXP_CONFIGDIR="$XDG_CONFIG_HOME"/tmuxp
export TMUXINATOR_CONFIG="$XDG_CONFIG_HOME"/tmuxinator
export PI_CODING_AGENT_DIR="$XDG_CONFIG_HOME"/pi/agent

# }}}

# https://unix.stackexchange.com/a/302418/287898
export LC_CTYPE=en_US.UTF-8
export LC_ALL=en_US.UTF-8

# export ELS_LOCAL=1


export PGPASSFILE="${XDG_CONFIG_HOME}/pg/.pgpass"
export PGSERVICEFILE="${XDG_CONFIG_HOME}/pg/pg_service.conf"

# disable weird highlighting of pasted text
# https://old.reddit.com/r/zsh/comments/c160o2/command_line_pasted_text/erbg6hy/
zle_highlight=('paste:none')

# make pasted bash-style snippets behave like they do in bash
# `# comment` lines are allowed instead of "command not found: #"
setopt interactive_comments
# an unmatched glob (`--include=*`, `foo[1]`, `?`) is passed through as-is instead of
# "zsh: no matches found" before the command even runs
unsetopt nomatch
# `!` is not history expansion ("zsh: event not found"). Uncomment if you never use `!!`/`sudo !!`
# unsetopt bang_hist

# weird, this should have already been done :/
builtin setopt aliases

# for newsboat
# export BROWSER="open %u"
unset BROWSER
export FLOX_DISABLE_METRICS=true

export DOCKER_CLI_HINTS=false

# default is 60
export COMPOSE_HTTP_TIMEOUT=120

# for ctop:
export DOCKER_HOST="unix://$HOME/.docker/run/docker.sock"

# https://github.com/ollama/ollama/issues/7762#issuecomment-2489192027
export OLLAMA_NUM_PARALLEL=1

export DEVPOD_HOME="$XDG_CONFIG_HOME"/devpod

export ZSH_EVALCACHE_DIR="$XDG_CACHE_HOME"/evalcache

export AQUA_GLOBAL_CONFIG="$XDG_CONFIG_HOME"/aquaproj-aqua/aqua.yaml

# https://github.com/jnsahaj/lumen
export LUMEN_AI_PROVIDER="openrouter"
export LUMEN_AI_MODEL="qwen/qwen3-coder:free"

export ZK_NOTEBOOK_DIR="$HOME/Notes"
export BAT_THEME="TwoDark"
# use `gO` to open a quickfix with a table of contents!
(( $+commands[nvim] )) && export MANPAGER='nvim +Man!'
source "$HOME"/.private_vars.sh 2>/dev/null
source "$HOMEBREW_PREFIX"/etc/grc.zsh 2>/dev/null # generic colorizer

export ENABLE_CLAUDEAI_MCP_SERVERS=false # configure my own instead
# export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=true
export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=false
export CLAUDE_CODE_EXPERIMENTAL_CODE_MODE=true
# export ANTHROPIC_BASE_URL="$OLLAMA_HOST"
# export ANTHROPIC_AUTH_TOKEN=ollama
# export ANTHROPIC_MODEL="qwen3:8b"
# export ANTHROPIC_DEFAULT_HAIKU_MODEL="$ANTHROPIC_MODEL"

export BASH_MAX_OUTPUT_LENGTH=15000

_evalcache mise activate zsh 2>/dev/null
export MISE_NODE_COREPACK=true

# _evalcache fnox activate zsh 2>/dev/null

# https://github.com/variadico/noti/blob/master/docs/noti.md#environment
export NOTI_NSUSER_SOUNDNAME="Hero"

export CODEX_HOME="$XDG_CONFIG_HOME/codex"

# https://pre-commit.com/#cli
export PRE_COMMIT_COLOR="always"

export PSQL_PAGER="pspg --clipboard-app=3"
export SKILL_EVAL_LLM_PROVIDER=nv_build

# set PLANTUML_LIMIT_SIZE=8192

export HOMEBREW_NO_ANALYTICS=1

# Ignore calls to docker login or logout and pretend they succeeded
export AWS_ECR_IGNORE_CREDS_STORAGE=true

export COMPOSER_MEMORY_LIMIT=-1

export EDITOR=nvim
export VIEWER="bat --paging=always"
export LANG=en_US.UTF-8

# https://github.com/robbyrussell/oh-my-zsh/tree/master/plugins/jira
export JIRA_DEFAULT_ACTION='dashboard'

# ssh {{{
# disable autossh port monitoring and use ServerAliveInterval and
# ServerAliveCountMax instead.
# https://www.everythingcli.org/ssh-tunnelling-for-fun-and-profit-autossh/
export AUTOSSH_PORT=0

# https://infosec.mozilla.org/guidelines/openssh#openssh-client (med slow)
# add all keys stored in keychain if they haven't been added yet
# ssh-add --apple-use-keychain --apple-load-keychain ~/.ssh/keys/* 2>/dev/null
# Start async background job
{
  if ! ssh-add -l &>/dev/null; then
    ssh-add --apple-use-keychain --apple-load-keychain ~/.ssh/keys/* &>/dev/null
  fi
} &!
# }}}

# gpg {{{
# https://unix.stackexchange.com/a/608921
# export PINENTRY_USER_DATA="USE_CURSES=1"
# }}}

# fzf {{{
export FZF_DEFAULT_OPTS="--multi"
export FZF_DEFAULT_COMMAND='ag --files-with-matches --skip-vcs-ignores -g ""'
# }}}

# }}}

# completion {{{
# adding a completion? Check here, it may already be there https://carapace-sh.github.io/carapace-bin/completers.html
export CARAPACE_BRIDGES='zsh,fish,bash,inshellisense'
# this might interfere with fzf-tab https://github.com/orgs/carapace-sh/discussions/2596
zstyle ':completion:*' format $'\e[2;37mCompleting %d\e[m'
{ source <(carapace _carapace) } 2>/dev/null
# bun completions
source "$HOME/.bun/_bun" 2>/dev/null

_evalcache acli completion zsh 2>/dev/null
_evalcache devpod completion zsh 2>/dev/null
# }}}

# functions and aliases {{{

# misc {{{
# alias info="info --vi-keys" # info -> pinfo is like top -> htop
alias pinfo="pinfo --rcfile=$XDG_CONFIG_HOME/pinfo/pinforc"
alias wget="wget --hsts-file=$XDG_DATA_HOME/wget-hsts"
alias updatedb="/usr/libexec/locate.updatedb" # remember to sudo
alias be="bundle exec"
alias ccusage="npx -y ccusage@latest"
# alias mycli="mycli --defaults-group-suffix=_mycli"
(( $+commands[kubecolor] && $+commands[kubectl] )) && {
  alias kubectl=kubecolor
  compdef kubecolor=kubectl
}
alias k="kubectl"
compdef k="kubectl"

alias d="docker"
compdef d="docker"

# iterm2 doesn't support kitty image protocol yet :/
# export CLAUDE_CODE_FORCE_TERMINAL_IMAGES=1

_claude_persistent_mcps() {
    # note: no extra commas
    # @latest: without it bunx runs a project's node_modules/.bin/strip-json-comments (old v1, leaves trailing commas)
    bunx strip-json-comments-cli@latest ~/.config/claude/persistent_mcps.jsonc | envsubst | jq
}

_claude_optional_mcps() {
    # note: no extra commas
    bunx strip-json-comments-cli@latest ~/.config/claude/optional_mcps.jsonc | envsubst | jq
}

_claude_inject_mcps() {
    local mcpServers="$1"
    jq --argjson mcpServers "$mcpServers" '.mcpServers = $mcpServers' ~/.claude.json > ~/.claude.json.tmp \
        && command mv ~/.claude.json.tmp ~/.claude.json
}

claude() {
    # Only inject persistent MCPs into ~/.claude.json before launching.
    # An update that fails (offline, rate limited) must not stop claude from starting.
    # command claude update
    mise upgrade claude
    _claude_inject_mcps "$(_claude_persistent_mcps)" && \
    command claude "$@"
}

claude-mcp() {
    # Always inject persistent MCPs; use fzf to select which optional ones to add.
    local optional all_optional selected keys_json filtered merged
    optional="$(_claude_optional_mcps)"

    selected="$(echo "$optional" | jq -r 'keys[]' | fzf --multi --prompt='Optional MCPs (TAB to select, ENTER to continue) > ')"

    if [[ -z "$selected" ]]; then
        echo "No optional MCPs selected, launching with persistent MCPs only."
    fi

    keys_json="$(echo "$selected" | jq -R . | jq -s .)"
    filtered="$(echo "$optional" | jq --argjson keys "$keys_json" \
        'with_entries(select(.key as $k | $keys | index($k) != null))')"

    merged="$(jq -s '.[0] * .[1]' <(_claude_persistent_mcps) <(echo "$filtered"))"
    _claude_inject_mcps "$merged" && command claude "$@"
}

alias pspg="pspg --clipboard-app=3"
compdef git-spice="gs"

alias acli-login="echo $JIRA_USER_API_KEY | acli jira auth login --site $JIRA_SITE --email $JIRA_USER_EMAIL --token"

# Public: pass the current ssh alias. Used by my promptline theme and .screenrc to show the alias in the PS1.
# servers don't like anything *-256color so I need to use screen via ssh
ssh () { env TERM=screen LC_SSH_ALIAS=$1 command ssh "$@"; }
autossh () { LC_SSH_ALIAS=$1 command autossh "$@"; }
compdef autossh="ssh"

# https://www.youtube.com/watch?v=Wl7CDe9jsuo&feature=youtu.be
alias mv="mv -iv"
alias cp="cp -riv"
alias mkdir="mkdir -vp"

# auto ls on cd. Only when stdout is a terminal: a plain `cd` function also printed the listing into
# `$(...)` captures and tool output (e.g. _yadm_encrypt_files returned `ls` output instead of files)
chpwd() { if [[ -o interactive && -t 1 ]]; then ls -F -A -G; fi; }
alias ..="cd .."
alias ....="cd ../.."
alias ......="cd ../../.."
alias du="grc --colour=auto /usr/bin/du"

# https://github.com/sharkdp/vivid/issues/25#issuecomment-450423306
(( $+commands[eza] )) && alias ls="eza"

alias ll='ls -lhA --classify=auto'
# phpx() { php -d xdebug.start_with_request=yes -dxdebug.mode=debug,develop -dxdebug.client_port=${XDEBUG_PORT:-9003} "$@"; }
alias work="tmuxinator start work --suppress-tmux-version-warning"
alias home="tmuxinator start home --suppress-tmux-version-warning"

alias rmf='rm -rf'
compdef rmf="rm"

mkcd() { mkdir $1 && cd $1; }
compdef mkcd="mkdir"

alias src="source ~/.zshrc"
alias jobs="jobs -l"

alias pso="ps -o pid,command"
alias art="php artisan"

# alias pc="phing -logger phing.listener.DefaultLogger"
# compdef pc="phing"
#
# alias pg="phing"
# compdef pg="phing"

alias news="BROWSER='open %u' newsboat"
alias privoxy="privoxy $XDG_CONFIG_HOME/privoxy/config"

k9s () {
    defaults read -g AppleInterfaceStyle &>/dev/null
    local skin_file=$([ $? -eq 0 ] && echo "$XDG_CONFIG_HOME"/k9s/skins/skin_dark.yaml || echo "$XDG_CONFIG_HOME"/k9s/skins/skin_light.yaml)
    command cp "$skin_file" "$XDG_CONFIG_HOME"/k9s/skins/skin.yaml
    command k9s "$@"
}

btop () {
    defaults read -g AppleInterfaceStyle &>/dev/null
    local config_file=$([ $? -eq 0 ] && echo "$XDG_CONFIG_HOME"/btop/btop-dark.conf || echo "$XDG_CONFIG_HOME"/btop/btop-light.conf)
    command cp "$config_file" "$XDG_CONFIG_HOME"/btop/btop.conf
    command btop "$@"
}

ctop () {
    defaults read -g AppleInterfaceStyle &>/dev/null
    if [ $? -eq 0 ]; then
        command ctop "$@"
    else
        command ctop -i "$@"
    fi
}


alias y="yadm"
compdef y="yadm"
alias upgrades="yadm bootstrap"

# save-dotfiles {{{
# Re-encrypt the yadm archive only when an encrypted source actually changed.
# yadm encrypt rewrites the entire GPG blob (ciphertext doesn't delta-compress),
# so encrypting on every save is what balloons the repo history.
_yadm_encrypt_files() {
  # Prints the exact set of files yadm would encrypt, one per line.
  # Mirrors yadm's parse_encrypt: git pathspec globs over untracked files.
  local yadm_repo="${XDG_DATA_HOME:-$HOME/.local/share}/yadm/repo.git"
  local encrypt_list="$HOME/.config/yadm/encrypt"
  [[ -d "$yadm_repo" && -f "$encrypt_list" ]] || return 1
  local -a include exclude
  local pat
  while IFS= read -r pat || [[ -n "$pat" ]]; do
    if [[ "${pat:0:1}" == "!" ]]; then
      exclude+=("--exclude=/${pat:1}")
    elif ! [[ "$pat" =~ ^[[:blank:]]*(#|$) ]]; then
      include+=("$pat")
    fi
  done < "$encrypt_list"
  (( ${#include[@]} )) || return 1
  (
    cd "$HOME" || exit 1
    GIT_DIR="$yadm_repo" GIT_WORK_TREE="$HOME" \
      git --glob-pathspecs ls-files --others -- "${exclude[@]}" -- "${include[@]}" 2>/dev/null
  )
}

_yadm_needs_encrypt() {
  # Returns 0 when yadm encrypt should run: first run, or any encrypted
  # source added/removed/changed since the last encrypt.
  local yadm_repo="${XDG_DATA_HOME:-$HOME/.local/share}/yadm/repo.git"
  local cache_dir="${XDG_CACHE_HOME:-$HOME/.cache}"
  local manifest="$cache_dir/yadm-encrypt.manifest"
  local file_list
  file_list="$(_yadm_encrypt_files)" || return 0  # uncertain -> encrypt (safe)
  local -a files=("${(@f)file_list}")
  files=("${(@)files:#}")
  local -a hashed
  local f h
  for f in "${files[@]}"; do
    h="$(cd "$HOME" && GIT_DIR="$yadm_repo" GIT_WORK_TREE="$HOME" git hash-object -- "$f" 2>/dev/null)" || return 0
    hashed+=("$h  $f")
  done
  local new_manifest="${(j:\n:)${(o)hashed}}"
  if [[ ! -f "$manifest" ]] || [[ "$new_manifest" != "$(<"$manifest")" ]]; then
    mkdir -p "$cache_dir"
    print -r -- "$new_manifest" >| "$manifest"
    return 0
  fi
  return 1
}

save-dotfiles () {
  _yadm_needs_encrypt && yadm encrypt
  yadm add -u && yadm ci -m ${1:-working} && yadm ps
}
# save-dotfiles () { yadm encrypt && yadm add -u && yadm ci -m ${1:-working} && yadm ps; }
# }}}

alias save-notes="wd notes && git add -A && git commit -am 'working' && git push"
alias save-queries="wd queries && git add -A && git commit -am 'working' && git push"

alias journal="zk journal"
alias notes="zk edit --interactive"
alias tmux-layout="tmux display-message -p \"#{window_layout}\""

# fuzzy wd
wf () { wd $(wd list | gsed '1d' | fzf | gsed -E 's/^ +(\w+).*$/\1/'); }

# ls colors by default
export CLICOLOR=1

# pretty-print PATH with line breaks
pretty-path () { tr : '\n' <<<"$PATH"; }

alias multitail="multitail -F $XDG_CONFIG_HOME/multitail/multitail.conf"

pgcli_service() {
    if [[ "$1" == service=* ]]; then
        service_name="${1#service=}"
        # Use psql to expand the service into a connection string
        conn_str=$(psql "service=$service_name" -At -c "SELECT ''" 2>/dev/null | sed 's/^$/dbname=/')
        # Fallback if the above doesn't work
        [[ -z "$conn_str" ]] && conn_str="service=$service_name"
        pgcli "$conn_str"
    else
        pgcli "$@"
    fi
}

# }}}

# phpunit {{{
alias pu="phpunitnotify"

# phpunit coverage
puc-html() { pu --coverage-html=./coverage "$@" && open coverage/index.html; }
alias puc='pu --coverage-cobertura="coverage/cobertura.xml"'
alias puf="pu --filter="

# phpunit watch
puw() {
    noglob ag -l -g \
        '(application|library|src|app|tests|spec|domain|adapter)/.*\.php' \
        | entr -c \
        noti --message "✅ ${PWD##*/} PHPUnit tests passed" \
        php \
        -dmemory_limit=2048M \
        -ddisplay_errors=on \
        -dxdebug.mode=off \
        ./vendor/bin/phpunit \
        --colors=always \
        "$@"
}

# phpunit coverage watch
pucw() {
    noglob ag -l -g \
        '(application|library|src|app|tests|spec|domain|adapter)/.*\.php' \
        | entr -cr \
        php \
        -dmemory_limit=2048M \
        -ddisplay_errors=on \
        -dxdebug.mode=coverage \
        ./vendor/bin/phpunit \
        --colors=always \
        --coverage-cobertura="coverage/cobertura.xml" \
        "$@"
}
# }}}

# composer {{{
alias c="composer"
compdef c="composer"
# }}}

# git {{{
alias g="git"
compdef g="git"
alias ts="tig status"
alias td="tig develop.."
# }}}

# go test {{{
alias gtw="noglob ag -l -g '.*\\.go' | entr -cr noti --message \"✅ Go tests passed\" go test"
# }}}

# phpspec {{{
alias psr="phpspecnotify"
alias psd="phpspec describe"
psw() {
    noglob ag -l -g '.*\.php' \
        | entr -cr \
        noti --message "✅ ${PWD##*/} PHPSpec passed" \
        php \
        -dmemory_limit=1024M \
        -ddisplay_errors=off \
        -dxdebug.mode=off \
        ./vendor/bin/phpspec run --no-interaction -vvv "$@"
}

# phpspec coverage
psc-html() {
    php -dxdebug.mode=coverage \
        -dmemory_limit=3G \
        ./vendor/bin/phpspec run \
        --config ./phpspec-coverage-html.yml \
        --no-interaction \
        --no-code-generation \
        -vvv \
        "$@" \
        && open coverage/index.html
}
alias psc="php \
    -dxdebug.mode=coverage \
    -dmemory_limit=2G \
    ./vendor/bin/phpspec run \
    --config=./phpspec-coverage.yml \
    --no-interaction \
    --no-code-generation \
    -vvv"

pscw() {
    noglob ag -l -g '.*\.php' \
        | entr -cr \
        noti --message "✅ ${PWD##*/} PHPSpec passed and converage generated" \
        php \
        -dxdebug.mode=coverage \
        -dmemory_limit=2G \
        ./vendor/bin/phpspec run \
        --config=./phpspec-coverage.yml \
        --no-interaction \
        --no-code-generation \
        -vvv \
        "$@"
}
# }}}

# pytest {{{
alias ptw="noglob ag -l -g '.*\\.py' | entr -cr noti --message \"✅ PyTest passed\" pytest"
# }}}

# pip {{{
# why is this so hard (to update all dependencies and store new versions in requirements.txt)?
alias pipu="pip-review --local --auto"
# }}}

# neovim {{{
alias v="nvim"
compdef v="nvim"

alias vim="nvim"
compdef vim="nvim"
# }}}

# phpunit {{{

phpunitnotify() {
    # php -dmemory_limit=2048M -ddisplay_errors=on ./vendor/bin/phpunit --colors "${@}"
    # autoloader is failing :(
    phpdbg -qrr -dmemory_limit=4096M -ddisplay_errors=on ./vendor/bin/phpunit --colors "${@}"
    [[ $? == 0 ]] && noti --message "✅ PHPUnit tests passed" ||
        noti --message "❌ PHPUnit tests failed"
}

phpspecnotify() {
    php \
        -dmemory_limit=2048M \
        -ddisplay_errors=on \
        -dxdebug.mode=off \
        ./vendor/bin/phpspec run "${@}"
    [[ $? == 0 ]] && noti --message "✅ Specs passed" ||
        noti --message "❌ Specs failed"
}

# pux() {
#     phpx -dmemory_limit=2048M -ddisplay_errors=on ./vendor/bin/phpunit --colors "${@}"
#     [[ $? == 0 ]] && noti --message "✅ PHPUnit tests passed" || noti --message "❌ PHPUnit tests failed"
# }
# }}}

# }}}

# source more files {{{
source "$HOME/.saatchirc" 2>/dev/null
# ensure the tmux term exists, otherwise some stuff like ncurses apps (e.g. tig) might break. This is very fast.
tic -x "$HOME/.support/tmux-256color.terminfo" &>/dev/null
tic -x "$HOME/.support/tmux.terminfo" &>/dev/null

# https://github.com/romkatv/powerlevel10k#does-powerlevel10k-always-render-exactly-the-same-prompt-as-powerlevel9k-given-the-same-config
ZLE_RPROMPT_INDENT=0

# source "$HOME"/.fzf.zsh 2>/dev/null # fuzzy finder - installed via yadm bootstrap (still from homebrew)
# source <(fzf --zsh)
_evalcache fzf --zsh 2>/dev/null
# }}}

# tmux dark mode watcher {{{
# Start tmux Dark/Light mode watcher silently once per login
WATCHER_PID_FILE="$HOME/.tmux-dark-mode-watcher.pid"

if [ ! -f "$WATCHER_PID_FILE" ] || ! kill -0 "$(cat "$WATCHER_PID_FILE")" 2>/dev/null; then
  dark-notify -c "$HOME/.support/tmux-dark-mode-watcher.sh" < /dev/null &!
  echo $! > "$WATCHER_PID_FILE"
fi
# }}}

# zsh options {{{
# https://hachyderm.io/@vonheikemen/109367664475938652 (fast)
autoload -U edit-command-line
zle -N edit-command-line
bindkey '^x^e' edit-command-line

# https://unix.stackexchange.com/questions/167582/why-zsh-ends-a-line-with-a-highlighted-percent-symbol
export PROMPT_EOL_MARK=''

# history: the default (2000 in memory, 1000 saved) trims old commands, and panes don't share it
HISTSIZE=100000
SAVEHIST=100000
setopt share_history hist_ignore_dups hist_ignore_space

# make ctrl-w stop at dashes like in bash (no "-" or "=")
WORDCHARS='*?_[]~&;!#$%^(){}<>'
# }}}

# zsh plugins config {{{

# fzf-tab {{{
# https://github.com/Aloxaf/fzf-tab#configure
(( $+commands[enable-fzf-tab] )) && enable-fzf-tab

# https://github.com/Aloxaf/fzf-tab/issues/32#issuecomment-1519639800
zstyle ':fzf-tab:*' query-string ''
# }}}


# zsh-autosuggest {{{
# https://github.com/zsh-users/zsh-autosuggestions#suggestion-strategy (this prevents me from typing more e.g. `php artisan ...`!)
export ZSH_AUTOSUGGEST_STRATEGY=(history completion)
export ZSH_AUTOSUGGEST_USE_ASYNC=1

# fix problem with zsh autosuggest color getting overwritten somewhere
typeset -g ZSH_AUTOSUGGEST_HIGHLIGHT_STYLE='fg=8'
# }}}

# zsh-notify {{{
# https://gist.github.com/marzocchi/14c47a49643389029a2026b4d4fec7ae
zstyle ':notify:*' error-icon "http://getdrawings.com/free-icon/x-mark-icon-57.png"
zstyle ':notify:*' error-title "❌ in #{time_elapsed}"
zstyle ':notify:*' error-sound 'Sosumi'
zstyle ':notify:*' success-icon "https://cdn1.iconfinder.com/data/icons/color-bold-style/21/34-512.png"
zstyle ':notify:*' success-title "✅ in #{time_elapsed}"
zstyle ':notify:*' success-sound 'default'
# }}}


zinit cdreplay -q

# }}}
