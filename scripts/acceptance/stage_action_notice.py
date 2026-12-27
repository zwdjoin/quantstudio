"""Stage a private, manually reviewed PDF transcription. No official admission."""
import argparse
import json
from pathlib import Path
from pfrt.datasets.action_notice import stage_notice

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('pdf','text','fields','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--source',required=True)
    a=p.parse_args()
    repo=Path(__file__).resolve().parents[2]
    if a.output.resolve().is_relative_to(repo):raise SystemExit('PRIVATE_OUTPUT_REQUIRED')
    print(stage_notice(source=a.source,pdf=a.pdf.read_bytes(),text=a.text.read_text(),
        fields=json.loads(a.fields.read_text()),output=a.output))
