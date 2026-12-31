#!/bin/sh
# Only interactive SSH login shells. Do not write into command or transfer streams.
case $- in
    *i*) if [ -n "${SSH_TTY:-}" ] && [ -t 1 ] && [ ! -e "$HOME/.hushlogin" ]; then
             /usr/lib/rockpis/login-info 2>/dev/null || :
         fi ;;
esac
