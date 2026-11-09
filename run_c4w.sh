#!/bin/bash
# C4W: the exact flags of the run that produced C4W_final.md (public LB 0.3622, 9 Nov 2026).
G4G_RAW=${G4G_RAW:-data/raw} G4G_CACHE=${G4G_CACHE:-cache} python -I scripts/run_agent.py --split Test \
  --model "vllmfile:runs/vllm/base2d.json|nothink" --out runs/c4w_Test --workers 24 \
  --max-turns 15 --max-calls 15 --max-gen 12000 --call-tokens 3000 --exec-timeout 180 \
  --dossier-chars 60000 --max-out 3000 --temperature 0.0 \
  --contract --premise --preload --csvdialect --entities --passages --typed --digest --lidar --codes --order file
