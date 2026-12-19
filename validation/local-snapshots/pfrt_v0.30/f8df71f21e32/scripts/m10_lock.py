from pathlib import Path
from importlib.metadata import distribution
from pip._vendor.packaging.requirements import Requirement
R=Path(__file__).resolve().parents[1];pending=['fastapi','uvicorn','pydantic','duckdb'];found={}
while pending:
    name=pending.pop().lower().replace('_','-')
    if name in found:continue
    d=distribution(name);found[name]=d.version
    for text in d.requires or []:
        req=Requirement(text)
        if req.marker is None or req.marker.evaluate({'extra':''}):pending.append(req.name)
(R/'requirements.lock').write_text('# Resolved runtime closure on current platform; other platforms require validation.\n'+''.join(f'{n}=={v}\n' for n,v in sorted(found.items())))
from pfrt.contracts import Health,JobRequest,Error
import json
(R/'packages/contracts/schema-v1.json').write_text(json.dumps({cls.__name__:cls.model_json_schema() for cls in [Health,JobRequest,Error]},indent=2))
