"""Platform capability boundary. No service installation or keychain access."""
from dataclasses import dataclass
@dataclass(frozen=True)
class Capabilities:
    system: str
    service_installation_verified: bool=False
    sandbox_verified: bool=False

def capabilities(system):
    if system not in {'Darwin','Windows','Linux'}:raise ValueError('UNSUPPORTED_PLATFORM')
    return Capabilities(system)
