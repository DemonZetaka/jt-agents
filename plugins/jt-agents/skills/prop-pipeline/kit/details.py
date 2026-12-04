"""Tiling detail normal maps (wood grain, stone, paper, metal).

pipeline.finish() calls generate() the first time a build asks for one, so there is normally no need to
run this by hand. They are written to <work>/details/ rather than shipped, because noise does not compress.
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image
from lib import texkit as tk

S = 1024


def generate(D):
    """Write the four T_Detail_*_N.png maps into folder D."""
    os.makedirs(D, exist_ok=True)
    # wood: long fibres + broad ripple, with open pores cut in
    ht = tk.fbm(S, 60, 0.5, 1, aniso=(1, 24)) * 0.7 + tk.fbm(S, 8, 1.5, 2, aniso=(1, 6)) * 0.3 - 0.8 * tk.smoothstep(0.75, 0.92, tk.fbm(S, 90, 0.3, 3, aniso=(1, 30)))
    Image.fromarray(tk.normal_from_height(ht, 6.0)).save(os.path.join(D, "T_Detail_WoodGrain_N.png"))
    # stone: lumpy grain with pits
    ht = tk.fbm(S, 30, 0.9, 4) * 0.6 + tk.fbm(S, 120, 0.3, 5) * 0.4 - 0.6 * tk.smoothstep(0.8, 0.95, tk.fbm(S, 50, 0.6, 6))
    Image.fromarray(tk.normal_from_height(ht, 6.0)).save(os.path.join(D, "T_Detail_Stone_N.png"))
    # paper: crossed fibres
    ht = tk.fbm(S, 70, 0.5, 7, aniso=(1, 5)) * 0.5 + tk.fbm(S, 40, 0.8, 8, aniso=(4, 1)) * 0.5
    Image.fromarray(tk.normal_from_height(ht, 5.0)).save(os.path.join(D, "T_Detail_Paper_N.png"))
    # metal: fine casting grain over slow unevenness
    ht = tk.fbm(S, 100, 0.3, 9) * 0.5 + tk.fbm(S, 20, 1.2, 10) * 0.5
    Image.fromarray(tk.normal_from_height(ht, 4.0)).save(os.path.join(D, "T_Detail_Metal_N.png"))


if __name__ == "__main__":
    from lib import pipeline as pl
    generate(pl.DETAILS)
    print("detail normals written to", pl.DETAILS)
