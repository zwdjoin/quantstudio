"""Compatibility entry point. Defaults to the complete L5 gate and propagates exit code."""
from quality_gate import entry as main
if __name__=='__main__':raise SystemExit(main())
