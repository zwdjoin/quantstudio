import re
SECRET=re.compile(r"(?i)(authorization\s*[:=]\s*(?:bearer\s+)?|(?:api[_-]?key|password|token)\s*[:=]\s*)[^\s,;]+")
def redact(text): return SECRET.sub(lambda m:m.group(1)+"[REDACTED]",text)
