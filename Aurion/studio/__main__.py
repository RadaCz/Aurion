
# Default studio CLI remains pipeline runner
import argparse
from studio.pipeline import process_all

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir")
    args = ap.parse_args()
    print(process_all(args.workdir))

if __name__ == "__main__":
    main()
