import hashlib
import math
import string

try:
    from argon2.low_level import hash_secret_raw, Type
    HAS_ARGON = True
    ARGON2_TYPE = Type.ID
except ImportError:
    HAS_ARGON = False
    ARGON2_TYPE = None

# Fixed KDF parameters. These MUST stay constant: any change alters every
# derived password. Bump PROFILE_V2 (and keep the old profile readable) instead
# of editing these values.
ARGON2_TIME_COST = 3
ARGON2_MEMORY_COST = 65536
ARGON2_PARALLELISM = 4
ARGON2_HASH_LEN = 32

SYMBOLS = "!@#$%^&*()_+-=[]{}|;:,.<>?/~"

# Salt profiles. The profile tag is part of the salt, so a future parameter
# change can coexist with passwords derived under the current profile.
PROFILE_V2 = "argon2id$v=19$m=65536,t=3,p=4"
PROFILE_LEGACY = "v1.3.0"  # salt prefix used by SECU <= 1.3.0


def build_salt(service, version, device_tag="", legacy=False):
    """Build the Argon2 salt. The service must already be normalized.

    v2:     argon2id$v=19$m=65536,t=3,p=4:{device}:{service}:{version}
    legacy: v1.3.0:{device}:{service}:{version}
    """
    profile = PROFILE_LEGACY if legacy else PROFILE_V2
    return f"{profile}:{device_tag}:{service}:{version}"


class CryptoEngine:
    @staticmethod
    def build_charset(upper=True, lower=True, numbers=True, symbols=True):
        allowed = ""
        if upper:
            allowed += string.ascii_uppercase
        if lower:
            allowed += string.ascii_lowercase
        if numbers:
            allowed += string.digits
        if symbols:
            allowed += SYMBOLS
        if not allowed:
            allowed = string.ascii_letters + string.digits
        return allowed

    @staticmethod
    def required_sets(upper=True, lower=True, numbers=True, symbols=True):
        """Character classes that must each appear at least once."""
        sets = []
        if upper:
            sets.append(string.ascii_uppercase)
        if lower:
            sets.append(string.ascii_lowercase)
        if numbers:
            sets.append(string.digits)
        if symbols:
            sets.append(SYMBOLS)
        return sets

    @staticmethod
    def _expand(seed_bytes, allowed, length, mix_length=True):
        charset_len = len(allowed)
        threshold = (256 // charset_len) * charset_len
        # Mixing the length in stops a 16-char password from being a prefix of
        # the 24-char password for the same inputs. Disabled for the legacy
        # profile, which must reproduce v1.3.0 byte for byte.
        if mix_length:
            context = seed_bytes + b"|len:" + length.to_bytes(2, "big") + b"|"
        else:
            context = seed_bytes
        password_chars = []
        counter = 0
        while len(password_chars) < length:
            block = hashlib.sha256(
                context + counter.to_bytes(4, "big")
            ).digest()
            for byte in block:
                if byte < threshold:
                    password_chars.append(allowed[byte % charset_len])
                    if len(password_chars) >= length:
                        break
            counter += 1
            if counter > 10000:
                raise RuntimeError(
                    "generate_password_deterministic: exhausted iteration limit"
                )
        return password_chars

    @staticmethod
    def _pick(seed_bytes, tag, step, modulo):
        # The trailing two zero bytes preserve the original attempt/index
        # material format so existing derived passwords do not change.
        material = (
            seed_bytes + b"|" + tag + b"|"
            + step.to_bytes(2, "big") + b"\x00\x00"
        )
        return int.from_bytes(hashlib.sha256(material).digest()[:8], "big") % modulo

    @staticmethod
    def _enforce_classes(seed_bytes, chars, required_sets):
        """Ensure every required class appears at least once, deterministically.

        Works in one pass: for each class that is missing, a position is chosen
        from a class that currently has more than one representative, so a
        satisfied class is never removed. Positions and characters are derived
        from the seed, so identical inputs still produce identical output.
        """
        out = list(chars)
        length = len(out)
        if length == 0:
            return out

        active = list(required_sets)
        if len(active) > length:
            # More classes than characters: pick a deterministic subset.
            offset = int.from_bytes(seed_bytes[:4], "big") % len(active)
            active = [active[(offset + i) % len(active)] for i in range(length)]

        def class_of(ch):
            for idx, members in enumerate(active):
                if ch in members:
                    return idx
            return -1

        for step, members in enumerate(active):
            if any(c in members for c in out):
                continue
            counts = [0] * len(active)
            for c in out:
                idx = class_of(c)
                if idx >= 0:
                    counts[idx] += 1
            candidates = [
                i for i, c in enumerate(out)
                if class_of(c) >= 0 and counts[class_of(c)] > 1
            ]
            if not candidates:
                # Every position holds the last of its class; only possible when
                # there are at least as many positions as classes, so pick any.
                candidates = list(range(length))
            pool = "".join(dict.fromkeys(members))
            pos = candidates[
                CryptoEngine._pick(seed_bytes, b"class-pos", step, len(candidates))
            ]
            pick = CryptoEngine._pick(seed_bytes, b"class-chr", step, len(pool))
            out[pos] = pool[pick]

        return out

    @staticmethod
    def generate_password_deterministic(seed_bytes, allowed, length, required_sets=(),
                                        mix_length=True):
        charset_len = len(allowed)
        if charset_len == 0:
            raise ValueError("Character set cannot be empty")
        if not isinstance(length, int) or isinstance(length, bool):
            raise ValueError("Password length must be an integer")
        if length <= 0:
            raise ValueError("Password length must be positive")
        if length > 0xFFFF:
            raise ValueError("Password length must be at most 65535")
        chars = CryptoEngine._expand(seed_bytes, allowed, length, mix_length)
        if required_sets:
            chars = CryptoEngine._enforce_classes(seed_bytes, chars, required_sets)
        return "".join(chars)

    @staticmethod
    def derive_password(
        master_password,
        service_salt,
        length,
        upper=True,
        lower=True,
        numbers=True,
        symbols=True,
        legacy=False,
    ):
        if not HAS_ARGON:
            raise RuntimeError("argon2-cffi is not installed")
        if not isinstance(length, int) or isinstance(length, bool) or not 1 <= length <= 128:
            raise ValueError("Password length must be an integer between 1 and 128")
        if not legacy and not any((upper, lower, numbers, symbols)):
            raise ValueError("At least one character class must be enabled")
        hash_bytes = hash_secret_raw(
            secret=master_password.encode("utf-8"),
            salt=service_salt.encode("utf-8"),
            time_cost=ARGON2_TIME_COST,
            memory_cost=ARGON2_MEMORY_COST,
            parallelism=ARGON2_PARALLELISM,
            hash_len=ARGON2_HASH_LEN,
            type=ARGON2_TYPE,
        )
        allowed = CryptoEngine.build_charset(upper, lower, numbers, symbols)
        required = () if legacy else CryptoEngine.required_sets(
            upper, lower, numbers, symbols
        )
        return CryptoEngine.generate_password_deterministic(
            hash_bytes, allowed, length, required, mix_length=not legacy
        )

    @staticmethod
    def charset_size(upper, lower, numbers, symbols):
        charset = CryptoEngine.build_charset(upper, lower, numbers, symbols)
        return max(len(charset), 1)

    @staticmethod
    def entropy(length, charset_size):
        return length * math.log2(charset_size)
