
# Aurion Orchestrator (outside locked core)
import argparse
from aurion.runner import run_contract

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("contract", help="Path to contract.json")
    ap.add_argument("workdir", help="Work directory")
    ap.add_argument("--load-defaults", action="store_true", help="Load default extensions")
    args = ap.parse_args()
    verdict = run_contract(args.contract, args.workdir, load_defaults=args.load_defaults)
    print(verdict)

if __name__ == "__main__":
    main()
