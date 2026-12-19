import re
PATTERN=re.compile(r'''(?i)((?:authorization\s*[:=]\s*(?:bearer\s+)?)|(?:(?:api[_-]?key|password|token)["']?\s*[:=]\s*["']?))([^\s,"';&}]+)''')
def redact(text):return PATTERN.sub(lambda m:m.group(1)+'[REDACTED]',text)
