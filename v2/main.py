"""V2 CLI entry point. Local inspection only; no marketplace session requests."""
import argparse
from pathlib import Path
from core.environment import check_environment
from session.cookie_manager import inspect_cookie_file
from session.session_checker import inspect_session
from product.url_parser import parse_product_url

def show(report, title):
    print(title)
    for key, value in report.items():
        print("{:20} : {}".format(key, value))

def run_init():
    report = check_environment(Path(__file__).resolve().parent)
    show(report, "SYSTEM INITIALIZATION")
    return 0 if all(value == "OK" for value in report.values()) else 1

def run_cookie(path):
    report = inspect_cookie_file(path)
    show(report, "COOKIE CHECK")
    return 0 if report["status"] == "READY" else 1

def run_session(path):
    report = inspect_session(inspect_cookie_file(path))
    show(report, "SESSION CHECK")
    return 0

def run_product(url):
    report = parse_product_url(url)
    show(report, "PRODUCT URL CHECK")
    return 0 if report["valid"] else 2

def menu():
    while True:
        print("\n" + "=" * 42)
        print(" TOKOPEDIA BOT V2 - INITIALIZATION CLI")
        print("=" * 42)
        print("[1] System initialization")
        print("[2] Cookie file check")
        print("[3] Session status (offline)")
        print("[4] Parse product URL")
        print("[0] Exit")
        choice = input("Select menu: ").strip()
        if choice == "1":
            run_init()
        elif choice == "2":
            run_cookie(input("Cookie file path: ").strip())
        elif choice == "3":
            run_session(input("Cookie file path: ").strip())
        elif choice == "4":
            run_product(input("Tokopedia product URL: ").strip())
        elif choice == "0":
            return
        else:
            print("Pilihan tidak valid.")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("init", help="Check local runtime prerequisites")
    cookie = sub.add_parser("cookie-check", help="Inspect a local cookie file without revealing its contents")
    cookie.add_argument("--file", default=None)
    session = sub.add_parser("session-check", help="Show offline session verification status")
    session.add_argument("--file", default=None)
    product = sub.add_parser("product-url", help="Parse a product URL without making a request")
    product.add_argument("url")
    args = parser.parse_args()
    if args.command is None:
        menu()
    elif args.command == "init":
        return run_init()
    elif args.command == "cookie-check":
        return run_cookie(args.file)
    elif args.command == "session-check":
        return run_session(args.file)
    elif args.command == "product-url":
        return run_product(args.url)

if __name__ == "__main__":
    raise SystemExit(main() or 0)
