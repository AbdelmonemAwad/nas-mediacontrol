#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (c) 2026 Abdelmonem Awad <eg2@live.com>
# Part of NAS MediaControl, https://github.com/AbdelmonemAwad/nas-mediacontrol
#
# This program is free software: you can redistribute it and/or modify it under the terms of the GNU
# General Public License as published by the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version. It comes without any warranty; see the LICENSE file.
#
# The other end of NAS MediaControl, for the container of a tool. It becomes that container's start command, asks the
# app every few seconds whether there is something to do, runs it, and sends back what it prints.
#
#   DESK         address of the app, http://192.168.1.10:8780
#   DESK_TOOL    name of the tool there
#   DESK_TOKEN   the word that lets this tool, and nothing else, report
#   RUN_<name>   one line for each action: the command that is run, split at its spaces
#   RUN_SETTINGS names of the variables the app may set for a run
#
# The app sends the name of an action and values for those variables, never a command. It needs sh and one of
# curl, wget or python3. A stopped run ends the container, so that nothing the tool started is left behind; the
# restart policy brings it back.
#
# Whatever takes time is started with & and waited for: a shell hears a signal while it waits, and not before a
# command in front of it has ended. Docker gives ten seconds.
: "${DESK:?}" "${DESK_TOOL:?}" "${DESK_TOKEN:?}"
case $DESK_TOOL in *[!a-z0-9-]*) echo "nas-mediacontrol: DESK_TOOL is not a name" >&2; exit 1 ;; esac
rm -rf "${TMPDIR:-/tmp}/nas-mediacontrol-$DESK_TOOL".??????   # what a start that was cut off has left
set -f
base="${DESK%/}/runner/$DESK_TOOL"
work=$(mktemp -d "${TMPDIR:-/tmp}/nas-mediacontrol-$DESK_TOOL.XXXXXX") || exit 1
# Once more when it did not go: a question that is still on its way may put a file there in the middle of it.
trap 'for _ in 1 2 3; do rm -rf "$work" 2> /dev/null && break; sleep 1; done' EXIT
: > "$work/none"
child='' reader='' id='' last='' code='' stop='' sent=0 size=0 beat=0 fresh=1 told='' refused='' limit=30 pause=${RUN_PAUSE:-5}

for with in curl wget python3 ''; do command -v "$with" > /dev/null 2>&1 && break; done
if [ -z "$with" ]; then echo "nas-mediacontrol: this image has no curl, wget or python3" >&2; exit 1; fi
once=''
if [ "$with" = wget ] && wget --version > /dev/null 2>&1; then once='-t 1'; fi   # that of GNU tries twenty times

say() { echo "$(date '+%Y-%m-%d %H:%M:%S') nas-mediacontrol: $*"; }

field() { sed -n "s/^$1=//p" "$work/answer" | head -n 1; }

number() { case $1 in ''|*[!0-9]*) return 1 ;; esac; }

rest() { sleep "$1" & wait $!; }

# talk <what> <file to send> [file for the answer]: fails when there is none, and $refused tells an answer that says
# no from silence.
talk() {
    refused='' into=${3:-$work/answer}
    case $with in
        curl) curl -fsS -m "$limit" -H "X-Desk-Tool: $DESK_TOKEN" -H 'Content-Type: application/octet-stream' --data-binary "@$2" -o "$into" "$base/$1" ;;
        wget) wget -q $once -T "$limit" --header "X-Desk-Tool: $DESK_TOKEN" --header 'Content-Type: application/octet-stream' --post-file "$2" -O "$into" "$base/$1" ;;
        *) python3 -c 'import sys, urllib.request as u
r = u.Request(sys.argv[1], open(sys.argv[2], "rb").read(), {"X-Desk-Tool": sys.argv[4], "Content-Type": "application/octet-stream"})
open(sys.argv[3], "wb").write(u.urlopen(r, timeout=int(sys.argv[5])).read())' "$base/$1" "$2" "$into" "$DESK_TOKEN" "$limit" ;;
    esac 2> "$work/trouble" &
    wait $!
    got=$?
    if [ "$got" -eq 0 ]; then
        if [ "$told" != yes ]; then say "connected to $DESK"; told=yes; fi
        return 0
    fi
    trouble=$(tail -n 1 "$work/trouble")
    case $with:$got:$trouble in curl:22:*|wget:8:*|*'HTTP Error '*|*'server returned error'*) refused=yes ;; esac
    if [ "$told" != no ]; then say "no answer from $DESK: $trouble"; told=no; fi
    return 1
}

# Sends what is new in the output, or every fourth second a sign of life. The app answers how much it has.
output() {
    size=$(($(wc -c < "$work/output")))
    if [ "$size" -gt "$sent" ]; then
        { tail -c "+$((sent + 1))" "$work/output" | head -c 400000 | LC_ALL=C tr '\000' ' '; } 2> /dev/null > "$work/part"   # one wget ends at a zero
        if [ ! -s "$work/part" ]; then refused=yes; return 1; fi   # there is no room to cut it
        talk "output?run=$id&at=$sent" "$work/part" || return 1
    else
        beat=$(((beat + 1) % 2))
        [ "$beat" -eq 0 ] || return 0
        talk "output?run=$id&at=$sent" "$work/none" || return 1
    fi
    at=$(field at)
    if number "$at" && [ "$at" -le "$size" ]; then sent=$at; fi
    stop=$(field stop)
}

# again <how often> <command>: until it succeeds. An app that is away is waited for, however long. One that is there and
# says no, or gets no more than a part of what is sent, is asked only so often.
again() {
    tries=$1
    shift
    until "$@"; do
        if [ -n "$refused" ] || talk "output?run=$id&at=$sent" "$work/none" || [ -n "$refused" ]; then
            tries=$((tries - 1))
            [ "$tries" -gt 0 ] || return 1
        fi
        rest $((pause * 2))
    done
}

all_sent() {
    before=$sent beat=1   # asked for once in any case: the app may have given the run up, and begins it anew
    output || return 1
    goal=$size   # something it left running may go on writing for ever
    while [ "$sent" -lt "$goal" ]; do
        if [ "$sent" = "$before" ]; then refused=yes; return 1; fi
        before=$sent
        output || return 1
    done
}

result() {   # as long as the app waits for one
    limit=300
    talk "result?run=$id" "$work/result.json"
    set -- $?
    limit=30
    return "$1"
}

report() { talk "done?run=$id&exit=$1" "$work/none" /dev/null; }

finish() {
    code=$1 last=$id
    say "run $id ended: $code"
    for _ in 1 2 3 4 5; do   # its last words are still on their way, or something it left running holds the line
        if [ -z "$reader" ] || ! kill -0 "$reader" 2> /dev/null; then break; fi
        rest 1
    done
    if [ -s "$work/result.json" ] && [ $(($(wc -c < "$work/result.json"))) -gt 20000000 ]; then
        printf '\nnas-mediacontrol: the result file is larger than 20 MB and was left out\n' >> "$work/output"
        rm -f "$work/result.json"
    fi
    again 12 all_sent
    if [ -s "$work/result.json" ]; then again 3 result; fi
    rm -f "$work/part" "$work/result.json"   # not the output: a signal that comes now looks at it once more
    again 12 report "$code"
    id=''
}

end_child() {   # <seconds it has for it>
    kill "$child" 2> /dev/null
    left=$1
    while kill -0 "$child" 2> /dev/null; do
        if [ "$left" -le 0 ]; then kill -9 "$child" 2> /dev/null; return; fi
        left=$((left - 1))
        rest 1
    done
}

begin() {
    next=$(field id) action=$(field action) command=''
    case $next in ''|*[!a-z0-9-]*) return ;; esac
    if [ "$next" != "$last" ]; then code=''; fi   # first: a signal between the two would tell the end of the last run as that of this one
    id=$next
    if [ "$id" = "$last" ]; then report "$code"; id=''; return; fi   # it was done, and the app did not hear it
    case $action in ''|*[!a-z0-9_]*) ;; *) eval "command=\${RUN_$action:-}" ;; esac
    rm -f "$work/output" "$work/pipe" "$work/result.json"   # new ones: something of the last run may still write
    : > "$work/output"
    sent=0 beat=0 stop='' reader=''
    if [ -z "$command" ]; then finish refused; return; fi
    say "run $id: $action"
    # Through a pipe, as docker does it: a script that writes to /dev/stderr would empty a file. When there is no room
    # for more, the rest is dropped, and the tool goes on.
    to="$work/output"
    if mkfifo "$work/pipe" 2> /dev/null; then
        to="$work/pipe"
        { cat >> "$work/output" || cat > /dev/null; } < "$work/pipe" 2> /dev/null &
        reader=$!
    fi
    (
        for name in ${RUN_SETTINGS:-}; do
            case $name in ''|*[!A-Z0-9_]*) continue ;; esac
            value=$(field "set.$name")
            if [ -n "$value" ]; then export "$name=$value"; fi
        done
        export RESULT_FILE="$work/result.json"
        exec $command
    ) > "$to" 2>&1 < /dev/null &
    child=$!
}

leave() {
    trap '' TERM INT
    limit=2
    if [ -n "$child" ] && kill -0 "$child" 2> /dev/null; then
        end_child 6
        code=${code:-interrupted}
    elif [ -n "$child" ]; then
        wait "$child"
        ended=$? code=${code:-$ended}
    fi
    if [ -n "$id" ] && [ -n "$code" ]; then
        all_sent
        if [ "$code" != interrupted ] && [ -s "$work/result.json" ]; then talk "result?run=$id" "$work/result.json"; fi
        report "$code"
    fi
    exit 0
}
trap leave TERM INT

actions=$(env | LC_ALL=C sed -n 's/^RUN_\([a-z0-9_]*\)=.*/\1/p' | tr '\n' ' ')
while :; do
    if [ -z "$child" ]; then
        printf 'actions=%s\nfresh=%s\n' "$actions" "$fresh" > "$work/part"
        if talk hello "$work/part"; then
            fresh=''
            begin
        fi
        [ -n "$child" ] || rest "$pause"
    elif kill -0 "$child" 2> /dev/null; then
        output
        if [ "$stop" = "$id" ]; then
            code=stopped
            end_child 20
            child=''
            finish stopped
            exit 0
        fi
        rest 2
    else
        wait "$child"
        ended=$? child=''
        finish "$ended"
    fi
done
