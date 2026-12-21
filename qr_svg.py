"""
纯 Python 零依赖 QR Code SVG 生成器（支持 Version 1-4, ECC-L, Byte 模式，适合局域网 URL 二维码）。
"""

from __future__ import annotations

# GF(256) 乘法表 (primitive poly 0x11d)
_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        nxt = [0] * (len(poly) + 1)
        for j, c in enumerate(poly):
            nxt[j] ^= c
            nxt[j + 1] ^= _gf_mul(c, _EXP[i])
        poly = nxt
    return poly


def _rs_encode(data: list[int], ec_count: int) -> list[int]:
    gen = _rs_gen_poly(ec_count)
    res = list(data) + [0] * ec_count
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


# Version 1..4 (ECC-L): (data_codewords, ec_codewords, align_centers)
_VERSIONS = {
    1: (19, 7, []),
    2: (34, 10, [6, 18]),
    3: (55, 15, [6, 22]),
    4: (80, 20, [6, 26]),
}


def make_qr_matrix(text: str) -> list[list[int]]:
    raw = text.encode("utf-8")
    ver = None
    for v in (1, 2, 3, 4):
        cap = _VERSIONS[v][0]
        # 4-bit mode + 8-bit len + payload + 4-bit terminator
        if len(raw) + 2 <= cap:
            ver = v
            break
    if ver is None:
        raise ValueError("URL 过长，超出 QR Version 4 容量")

    data_cw, ec_cw, aligns = _VERSIONS[ver]
    size = 17 + 4 * ver

    # 1. 编码比特流 (Byte mode = 0100)
    bits: list[int] = [0, 1, 0, 0]
    for i in range(7, -1, -1):
        bits.append((len(raw) >> i) & 1)
    for b in raw:
        for i in range(7, -1, -1):
            bits.append((b >> i) & 1)
    for _ in range(min(4, data_cw * 8 - len(bits))):
        bits.append(0)
    while len(bits) % 8 != 0:
        bits.append(0)

    codewords = []
    for i in range(0, len(bits), 8):
        byte = 0
        for j in range(8):
            byte = (byte << 1) | bits[i + j]
        codewords.append(byte)

    pad_bytes = [0xEC, 0x11]
    pi = 0
    while len(codewords) < data_cw:
        codewords.append(pad_bytes[pi % 2])
        pi += 1

    ec = _rs_encode(codewords, ec_cw)
    all_cw = codewords + ec
    stream: list[int] = []
    for cw in all_cw:
        for i in range(7, -1, -1):
            stream.append((cw >> i) & 1)

    # 2. 初始化矩阵 (-1 = 未填充, 0 = 白, 1 = 黑)
    grid = [[-1] * size for _ in range(size)]
    reserved = [[False] * size for _ in range(size)]

    def set_mod(r: int, c: int, val: int) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            reserved[r][c] = True

    # 定位图形 (Finder patterns)
    for fr, fc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for r in range(-1, 8):
            for c in range(-1, 8):
                rr, cc = fr + r, fc + c
                if 0 <= rr < size and 0 <= cc < size:
                    in_outer = 0 <= r <= 6 and 0 <= c <= 6
                    on_border = r in (0, 6) or c in (0, 6)
                    in_inner = 2 <= r <= 4 and 2 <= c <= 4
                    set_mod(rr, cc, 1 if (in_outer and (on_border or in_inner)) else 0)

    # 对齐图形 (Alignment patterns)
    for ar in aligns:
        for ac in aligns:
            if reserved[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = 1 if (max(abs(dr), abs(dc)) in (0, 2)) else 0
                    set_mod(ar + dr, ac + dc, val)

    # 定时图形 (Timing patterns)
    for i in range(8, size - 8):
        if not reserved[6][i]:
            set_mod(6, i, 1 - (i % 2))
        if not reserved[i][6]:
            set_mod(i, 6, 1 - (i % 2))

    # Dark module + 预留格式信息区
    set_mod(4 * ver + 9, 8, 1)
    for i in range(9):
        if not reserved[8][i]:
            reserved[8][i] = True
            grid[8][i] = 0
        if not reserved[i][8]:
            reserved[i][8] = True
            grid[i][8] = 0
    for i in range(size - 8, size):
        reserved[8][i] = True
        grid[8][i] = 0
        reserved[i][8] = True
        grid[i][8] = 0

    # 3. 蛇形填充数据位 + Mask 0 ((r + c) % 2 == 0)
    bit_idx = 0
    col = size - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not reserved[r][c]:
                    b = stream[bit_idx] if bit_idx < len(stream) else 0
                    bit_idx += 1
                    if (r + c) % 2 == 0:
                        b ^= 1
                    grid[r][c] = b
        col -= 2
        up = not up

    # 4. 写入格式信息 (ECC-L = 01, Mask 0 = 000 -> 15-bit format = 0x77C4)
    fmt = 0x77C4
    fmt_bits = [(fmt >> (14 - i)) & 1 for i in range(15)]
    coords1 = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    coords2 = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8), (8, size - 8),
        (8, size - 7), (8, size - 6), (8, size - 5), (8, size - 4),
        (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for idx, bit in enumerate(fmt_bits):
        r1, c1 = coords1[idx]
        r2, c2 = coords2[idx]
        grid[r1][c1] = bit
        grid[r2][c2] = bit

    return grid


def make_qr_svg(text: str, module_px: int = 6, quiet: int = 3) -> str:
    grid = make_qr_matrix(text)
    n = len(grid)
    total = (n + 2 * quiet) * module_px
    rects = []
    for r, row in enumerate(grid):
        for c, val in enumerate(row):
            if val:
                x = (c + quiet) * module_px
                y = (r + quiet) * module_px
                rects.append(f'<rect x="{x}" y="{y}" width="{module_px}" height="{module_px}"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {total} {total}" '
        f'width="{total}" height="{total}" shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#ffffff" rx="8"/>'
        f'<g fill="#111318">{"".join(rects)}</g></svg>'
    )
