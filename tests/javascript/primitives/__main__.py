"""Compare locally generated primitive Script completions across four engines."""
from ..execution import NATIVE, PSI
from ..values import compare

if __name__ == "__main__":
    raise SystemExit(compare("compare.javascript_completions", NATIVE, PSI, script=True))
