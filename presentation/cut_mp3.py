"""Cut the first N seconds of an MP3 at frame boundaries (no re-encoding, no extra tools).
Usage: python cut_mp3.py <input.mp3> <output.mp3> <seconds>"""
import sys

BITRATES = {1: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
            2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160]}
RATES = {3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000]}

def cut(src, dst, seconds):
    data = open(src, "rb").read()
    i = 0
    if data[:3] == b"ID3":                               # skip the ID3v2 tag
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        i = 10 + size
    out, t, frames = bytearray(), 0.0, 0
    while i + 4 <= len(data) and t < seconds:
        h = int.from_bytes(data[i:i + 4], "big")
        if (h >> 21) & 0x7FF != 0x7FF:                   # not a frame sync: move on
            i += 1; continue
        ver, layer = (h >> 19) & 3, (h >> 17) & 3
        br_i, sr_i, pad = (h >> 12) & 15, (h >> 10) & 3, (h >> 9) & 1
        if ver == 1 or layer != 1 or br_i in (0, 15) or sr_i == 3:   # only MPEG Layer III frames
            i += 1; continue
        br = BITRATES[1 if ver == 3 else 2][br_i] * 1000
        sr = RATES[ver][sr_i]
        spf = 1152 if ver == 3 else 576
        length = (144 if ver == 3 else 72) * br // sr + pad
        frame = data[i:i + length]
        if frames == 0 and (b"Xing" in frame[:64] or b"Info" in frame[:64]):
            i += length; frames += 1; continue           # drop the old length header
        out += frame; t += spf / sr; i += length; frames += 1
    open(dst, "wb").write(out)
    print(f"{dst}: {t:.1f} s, {len(out) / 1e6:.2f} MB")

if __name__ == "__main__":
    cut(sys.argv[1], sys.argv[2], float(sys.argv[3]))
