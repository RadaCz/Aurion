
import argparse
from studio.http_api import serve

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("workdir", nargs="?", default="studio_work")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8080)
    args = ap.parse_args()
    try:
        serve(args.workdir, host=args.host, port=args.port)
    except KeyboardInterrupt:
        return 0

if __name__ == "__main__":
    main()
