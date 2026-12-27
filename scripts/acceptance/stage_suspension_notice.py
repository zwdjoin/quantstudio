"""Stage a private suspension or resumption notice transcription."""
import argparse
import json
from pathlib import Path
from pfrt.datasets.suspension_notice import stage_suspension

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('document','text','fields','output'):p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--source',required=True)
    a=p.parse_args()
    if a.output.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit('PRIVATE_OUTPUT_REQUIRED')
    print(stage_suspension(source=a.source,document=a.document.read_bytes(),text=a.text.read_text(),
        fields=json.loads(a.fields.read_text()),output=a.output))
