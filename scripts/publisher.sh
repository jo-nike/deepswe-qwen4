#!/usr/bin/env bash
# Start, stop or check the publisher loop. Pid and log live in .publisher/ (gitignored).
set -euo pipefail
cd "$(dirname "$0")/.."
PID=.publisher/publisher.pid LOG=.publisher/publisher.log
running() { [[ -f $PID ]] && kill -0 "$(cat $PID)" 2>/dev/null; }
case "${1:-status}" in
  start)
    if running; then echo "already running, pid $(cat $PID)"; exit 0; fi
    nohup python3 -u scripts/publish.py "${@:2}" >> $LOG 2>&1 &
    echo $! > $PID; echo "started, pid $!, log $LOG" ;;
  stop)
    if running; then kill "$(cat $PID)"; echo "stopped pid $(cat $PID)"; else echo "not running"; fi
    rm -f $PID ;;
  restart) "$0" stop; "$0" start "${@:2}" ;;
  status)
    if running; then echo "running, pid $(cat $PID)"; else echo "not running"; fi
    tail -n 5 $LOG 2>/dev/null || true ;;
  *) echo "usage: $0 start|stop|restart|status"; exit 2 ;;
esac
