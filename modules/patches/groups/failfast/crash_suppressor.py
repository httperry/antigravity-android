"""
crash_suppressor.py - Bypasses preinit CPU feature check and preinit atomic flag initialization for ARMv8.0-A CPUs.
"""
import re
from typing import Tuple, Dict, Any, List, Union

TARGET_CPU_RE = re.compile(
    rb"....\x0a\x60\x90\x52....\xe9\x03\x28\x2a\x3f\x01\x0a\xea\xe1\x02\x00\x54\xe8\x03\x38\x36\xe8\x04\x50\x36",
    re.S,
)
REPLACEMENT_CPU = bytes.fromhex("190000141f2003d51f2003d51f2003d51f2003d51f2003d51f2003d51f2003d5")

TARGET_ATOMIC_RE = re.compile(
    rb"((?:....){2})\x29\x00\x80\x52\x08\x01\xe9\xf8\x48\x00\x00\xb4\xc0\x03\x5f\xd6\x1f\x20\x03\xd5",
    re.S,
)
TARGET_ATOMIC_ALT_RE = re.compile(
    rb"((?:....){2})\x29\x00\x80\x52\x08\x01\xe9\xf8\x48\x00\x00\xb4\xc0\x03\x5f\xd6",
    re.S,
)
ATOMIC_TAIL_REPL = bytes.fromhex("090140f92a008052490000b4c0035fd60a0100f9")
ATOMIC_TAIL_REPL_16 = bytes.fromhex("1f2003d51f2003d51f2003d5c0035fd6")
REPL_ATOMIC_RE = re.compile(
    rb"(?:....){2}(?:"
    + re.escape(ATOMIC_TAIL_REPL)
    + rb"|"
    + re.escape(ATOMIC_TAIL_REPL_16)
    + rb")",
    re.S,
)

def find_all(data: Union[bytes, bytearray, memoryview], pattern: bytes) -> List[int]:
    matches = []
    pos = 0
    while True:
        pos = data.find(pattern, pos)
        if pos == -1:
            break
        matches.append(pos)
        pos += len(pattern)
    return matches

def apply(data: bytearray, verify: bool = False, dry_run: bool = False, allow_missing: bool = False) -> Tuple[bool, Dict[str, Any]]:
    raw_cpu = [m.start() for m in TARGET_CPU_RE.finditer(data)]
    repl_cpu = find_all(data, REPLACEMENT_CPU)

    atomic_matches = [(m.start(), m.group(1), ATOMIC_TAIL_REPL) for m in TARGET_ATOMIC_RE.finditer(data)]
    if not atomic_matches:
        atomic_matches = [(m.start(), m.group(1), ATOMIC_TAIL_REPL_16) for m in TARGET_ATOMIC_ALT_RE.finditer(data)]
    raw_atomic = atomic_matches
    repl_atomic = [m.start() for m in REPL_ATOMIC_RE.finditer(data)]

    info = {
        "name": "failfast_cpu_and_atomic",
        "cpu_raw": [hex(x) for x in raw_cpu],
        "cpu_patched": [hex(x) for x in repl_cpu],
        "atomic_raw": [hex(x[0]) for x in raw_atomic],
        "atomic_patched": [hex(x) for x in repl_atomic]
    }

    cpu_total = len(raw_cpu) + len(repl_cpu)
    atomic_total = len(raw_atomic) + len(repl_atomic)

    if (cpu_total == 0 or atomic_total == 0):
        if allow_missing:
            info["status"] = "skipped_missing"
            return True, info
        info["status"] = "missing_signature"
        return False, info

    if verify:
        v_ok = (len(raw_cpu) == 0 and len(repl_cpu) >= 1 and len(raw_atomic) == 0 and len(repl_atomic) >= 1)
        info["status"] = "verified" if v_ok else "unverified"
        return v_ok, info

    if len(raw_cpu) == 0 and len(raw_atomic) == 0:
        info["status"] = "already_patched"
        return True, info

    if not dry_run:
        for pos in raw_cpu:
            data[pos:pos + len(REPLACEMENT_CPU)] = REPLACEMENT_CPU
        for pos, prefix, tail in raw_atomic:
            repl_bytes = prefix + tail
            data[pos:pos + len(repl_bytes)] = repl_bytes
        info["status"] = "patched"
    else:
        info["status"] = "dry_run"

    return True, info
