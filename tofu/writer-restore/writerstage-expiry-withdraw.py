import os
import sys

try:
    if sys.flags.isolated and sys.dont_write_bytecode and sys.argv == ["/usr/libexec/writerstage-expiry/withdraw"]:
        os.setgroups([])
        sys.path.insert(0, "/usr/libexec/writerstage-expiry")
        import package_expiry
        package_expiry.expire()
        os._exit(0)
finally:
    os._exit(1)
