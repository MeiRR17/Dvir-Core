"""Controller-only artifact verification on POSIX. Root must be trusted."""
import hashlib
import os
import stat
from evidence import validate_record

def verify_artifact(root, record):
    validate_record(record)
    a = record["artifact"]
    parts = a["path"].split("/")
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
    fd = os.open(root, flags)
    try:
        for part in parts[:-1]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        file_fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
        try:
            before = os.fstat(file_fd)
            if not stat.S_ISREG(before.st_mode) or before.st_size != a["byte_length"]:
                return False
            digest = hashlib.sha256()
            remaining = before.st_size
            while remaining:
                block = os.read(file_fd, min(remaining, 65536))
                if not block:
                    return False
                digest.update(block)
                remaining -= len(block)
            if os.read(file_fd, 1):
                return False
            after = os.fstat(file_fd)
            return (before.st_size, before.st_mtime_ns, before.st_ctime_ns) == (after.st_size, after.st_mtime_ns, after.st_ctime_ns) and digest.hexdigest() == a["sha256"]
        finally:
            os.close(file_fd)
    finally:
        os.close(fd)
