#!/bin/bash
# usage: run_shards.sh <arm>   runs or resumes 8 shards of tools/box_run/full600_shard.py on the src of scratch/wt_run (a worktree at the commit to run) against the box shim via a tunnel on 11435
ARM=$1; R=/Users/alexchilton/PycharmProjects/genai4good; L=$R/logs/box_run1
echo "start $(date)"
ssh -N -o ServerAliveInterval=30 -o ExitOnForwardFailure=yes ${BOX_SSH_OPTS:?set BOX_SSH_OPTS} -L 11435:127.0.0.1:11434 "${BOX:?set BOX=user@host}" &
TUN=$!
for i in $(seq 1 20); do curl -s -m3 127.0.0.1:11435/api/tags | grep -q qwen && break; sleep 1; done
curl -s -m3 127.0.0.1:11435/api/tags || { echo "tunnel not healthy"; kill $TUN; exit 1; }; echo
cd $R/scratch/wt_run && git log -1 --oneline
P=()
for s in 0 1 2 3 4 5 6 7; do
  OLLAMA_URL=http://127.0.0.1:11435 MUNICIPAL_QA_MODEL=qwen2.5-3b-trim $R/.venv/bin/python -u -W ignore $R/tools/box_run/full600_shard.py $L/${ARM}_s$s.jsonl $s 8 >> $L/${ARM}_s$s.log 2>&1 &
  P+=($!)
done
for p in "${P[@]}"; do wait $p; echo "shard pid $p exit $?"; done
kill $TUN; echo "rows: $(cat $L/${ARM}_s*.jsonl | wc -l)"; echo "end $(date)"
