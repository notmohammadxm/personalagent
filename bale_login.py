from __future__ import annotations

import asyncio
import getpass
import sys


def main():
    try:
        from balelink import BaleClient
    except Exception as exc:
        print(f"Could not load balelink: {exc}")
        input("Press Enter to close...")
        return 1
    session = sys.argv[1] if len(sys.argv) > 1 else "personalagent"
    phone = input("Bale phone number (with country code if needed): ").strip()
    if not phone:
        print("Phone number is required.")
        input("Press Enter to close...")
        return 1

    async def run():
        client = BaleClient(session)
        if not client.is_logged_in:
            await client.login(
                phone,
                code=lambda: input("Bale verification code: ").strip(),
                password=lambda: getpass.getpass("Bale two-step password (if enabled): "),
            )

    try:
        asyncio.run(run())
        print("\nBale login saved. You can close this window.")
    except Exception as exc:
        print(f"\nLogin failed: {exc}")
    input("Press Enter to close...")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
