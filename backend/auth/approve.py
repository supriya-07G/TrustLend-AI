"""Local operator command. Never grant access based solely on the submitted name."""
import argparse
from backend.auth.registration import approve

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Approve a verified portal account")
    parser.add_argument("email")
    parser.add_argument("role", choices=["lender", "auditor", "admin"])
    args = parser.parse_args()
    try:
        approve(args.email, args.role)
    except ValueError as error:
        parser.error(str(error))
    print("Approved. The user can now sign in with their password and one-time code.")
