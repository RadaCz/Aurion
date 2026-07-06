
import sys
from .runtime import run
from .ports import VALIDATORS, CRITERIA

# defaults
VALIDATORS["noop"] = lambda wd: {"ok": True}
CRITERIA["always"] = lambda wd: True

if __name__ == "__main__":
    print(run(sys.argv[1], sys.argv[2]))
