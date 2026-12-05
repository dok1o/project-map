import re

# Files with keys and passwords. They are never read, shown or opened.
PRIVATE = re.compile(r"^\.env|^id_(rsa|ed25519|ecdsa)|credential|secrets?\.|service.?account|\.(pem|key|pfx|p12|ppk|kdbx)$", re.I)
