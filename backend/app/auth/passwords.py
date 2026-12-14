"""Password hashing (bcrypt) and password policy.

bcrypt only uses the first 72 BYTES of a password. New passwords longer than
72 UTF-8 bytes are rejected by the policy, so nothing is ever silently
truncated. Verification applies the same 72-byte cut that the original
project used when hashing, so existing accounts keep working.
"""
import os
import re

import bcrypt

MIN_LENGTH = 10
MAX_BYTES = 72
ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))  # tests lower this for speed


def password_problems(pw: str) -> list[str]:
    problems = []
    if len(pw) < MIN_LENGTH:
        problems.append(f"Password must be at least {MIN_LENGTH} characters.")
    if len(pw.encode("utf-8")) > MAX_BYTES:
        problems.append(f"Password must be at most {MAX_BYTES} bytes (bcrypt limit).")
    if not re.search(r"[a-z]", pw) or not re.search(r"[A-Z]", pw):
        problems.append("Password must contain upper- and lower-case letters.")
    if not re.search(r"\d", pw):
        problems.append("Password must contain a digit.")
    if not re.search(r"[^A-Za-z0-9]", pw):
        problems.append("Password must contain a symbol.")
    return problems


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode("utf-8")[:MAX_BYTES], bcrypt.gensalt(rounds=ROUNDS)).decode("utf-8")


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode("utf-8")[:MAX_BYTES], hashed.encode("utf-8"))
    except Exception:
        return False
