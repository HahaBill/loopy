#!/usr/bin/env bash
# What a runner started, so that a stop ends exactly that and nothing else. Sourced by run_stage3.sh.
#
# The runner used to stop with `kill 0`, which signals the whole process group. Started from a launcher without job
# control (a scheduler, another script, a notebook), that group also holds the launcher and whatever else it
# started. Here every long command runs through `started`, which remembers its process id, and a stop signals only
# the ids this run started: the command the main shell waits for, and each student worker, which then stops its own
# command. A command that is stopped this way leaves no row, so the next start runs it again.

CHILD=""    # the command this shell is waiting for, if any
WORKERS=()  # "pid:name" of each background worker of the main shell

started() {  # a command and its arguments: runs it in the background and waits, so a stop is handled at once
  "$@" &
  CHILD=$!
  wait "$CHILD"
  local STATUS=$?
  CHILD=""
  return "$STATUS"
}

stop_run() {  # the main shell's answer to INT and TERM
  trap - INT TERM
  echo "stopping stage 3 and its workers"
  local W
  [ -z "$CHILD" ] || kill "$CHILD" 2>/dev/null
  for W in ${WORKERS[@]+"${WORKERS[@]}"}; do
    kill "${W%%:*}" 2>/dev/null
  done
  wait
  exit 130
}

worker() {  # the first line of a background worker: on TERM it stops its own command, waits for it and ends
  CHILD=""
  WORKERS=()  # the main shell's list, copied in when this worker started; the other workers are not this one's
  trap 'trap - TERM; [ -z "$CHILD" ] || kill "$CHILD" 2>/dev/null; wait; exit 143' TERM
}
