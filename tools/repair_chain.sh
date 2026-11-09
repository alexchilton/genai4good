#!/bin/bash
# repair_chain.sh N PREV_TRAIN_TAG "files to add" MSGFILE BASE_TAG NEW_TAG IDS_JSON
# regression N (gate: scores >= [1,1,0.983,0.9], Train unchanged vs PREV unless TRAIN_ANY=1) -> commit -> NEW = BASE with IDS re-answered
# SYNTH=1 also runs synthetic set 2 (dev/synth2) on the committed snapshot. Run from anywhere: tools/repair_chain.sh ...
# Tests: .venv/bin/python -W ignore tools/runtests.py .
N=$1; PREV=$2; FILES=$3; MSG=$4; BASE=$5; NEW=$6; IDS=$7
W=$(cd "$(dirname "$0")/.." && pwd); J=${J:-$W/scratch/chain}; mkdir -p $J; PY=$W/.venv/bin/python   # J: logs and snapshots (gitignored scratch/)
exec >> $J/chain$N.log 2>&1
export MUNICIPAL_QA_MODEL=qwen2.5-3b-trim
cd $W
echo "$(date) regression $N starts"
($PY -W ignore -u src/run_answers.py --files dev/dev_record.jsonl,dev/dev_record_nofile.jsonl,dev/dev_synth.jsonl,dev/test_expected.jsonl; $PY -W ignore -u src/run_train.py --tag fix${N}_qwen2_5_3b) > logs/fix_ab/all${N}_qwen2_5_3b.out 2>&1
ok=$($PY - $PREV $N <<'PYX'
import json, re, sys
p, n = sys.argv[1], sys.argv[2]
a=[json.loads(l)['answer'] for l in open(f'logs/train_fix{p}_qwen2_5_3b.jsonl')]; b=[json.loads(l)['answer'] for l in open(f'logs/train_fix{n}_qwen2_5_3b.jsonl')]
v=[float(x) for x in re.findall(r'ANSWER SCORE \S+: ([\d.]+)', open(f'logs/fix_ab/all{n}_qwen2_5_3b.out').read())]
ch=sum(x!=y for x,y in zip(a,b)); print(f"train changed {ch} of {len(a)}; scores {v}", file=sys.stderr)
import os
if ch: [print(f'TRAIN CHANGED {x["id"][:8]}:\n  was: {x["answer"][:300]}\n  now: {y["answer"][:300]}', file=sys.stderr) for x, y in zip(map(json.loads, open(f'logs/train_fix{p}_qwen2_5_3b.jsonl')), map(json.loads, open(f'logs/train_fix{n}_qwen2_5_3b.jsonl'))) if x['answer'] != y['answer']]
print('yes' if (ch == 0 or os.environ.get('TRAIN_ANY')) and len(v) == 4 and all(x >= y - 1e-9 for x, y in zip(v, [1.0, 1.0, 0.983, 0.9])) else 'no')
PYX
)
echo "$(date) gate: $ok"
[ "$ok" = yes ] || { echo "STOP: regression $N below the bar; nothing committed"; exit 1; }
git add $FILES && git commit -q -F $MSG && git push -q; C=$(git rev-parse --short HEAD); echo "committed $C"
Z=$J/zsnap_$NEW; rm -rf $Z; mkdir -p $Z; git archive HEAD src | tar -x -C $Z; ln -s $W/data $Z/data; ln -s $W/logs $Z/logs; echo $C > $Z/COMMIT
$PY - $BASE $NEW $IDS <<'PYX'
import json, sys
base, new, ids = sys.argv[1:]
flag=set(json.load(open(ids)))
L=[json.loads(l) for l in open(f'logs/test_{base}.jsonl')]
keep=[a for a in L if a['id'] not in flag]
open(f'logs/test_{new}.jsonl','w').write(''.join(json.dumps(a)+'\n' for a in keep))
json.dump(sorted(flag), open(f'logs/{new}_flagged_ids.json','w'))
print(f"{new} seeded with {len(keep)} {base} answers; {len(flag)} rows to re-answer")
PYX
echo "$(date) $NEW on $C starts"
mkdir -p $Z/submissions; cd $Z && [ -n "$SYNTH" ] && (cd $W/dev/synth2 && $PY -W ignore -u run_synth2.py $Z/src $J/synth2_fix$N.jsonl both > $J/synth2_fix$N.out 2>&1; echo "$(date) synth2:"; tail -14 $J/synth2_fix$N.out); cd $Z && $PY -W ignore -u src/make_submission.py --tag $NEW > $J/z$NEW.out 2>&1; echo "$(date) $NEW run exit $?: $(wc -l < $W/logs/test_$NEW.jsonl) answers"
$PY -W ignore -u src/make_submission.py --tag $NEW --write 2>&1 | tail -1; mkdir -p $W/submissions && cp $Z/submissions/$NEW.md $W/submissions/$NEW.md && echo "copied to $W/submissions/$NEW.md"
echo "$(date) chain done"
