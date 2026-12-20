from .paths import DATA as FL


def filepath(n):
    return FL / "Templates/Minimal/Basic/Basic.flp" if n == "basic" else FL / n


def read(n):
    data = filepath(n).read_bytes()
    assert data[:4] == b"FLhd"
    assert data[14:18] == b"FLdt"
    assert len(data) == 22 + int.from_bytes(data[18:22], "little")
    i = 22
    ev = []
    while i < len(data):
        e = data[i]
        i += 1
        size = 1 << (e // 64)
        if e >= 192:
            size = 0
            s = 0
            while True:
                b = data[i]
                i += 1
                size |= (b & 127) << s
                if b < 128:
                    break
                s += 7
        ev.append((e, data[i : i + size]))
        i += size
    return data[:22], ev
