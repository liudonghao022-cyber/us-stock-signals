# -*- coding: utf-8 -*-
"""按 dist.js 的 schema 重生成 dist_d1.js（hist/mu/median/sd/norm/pos_share|neg_share）。"""
import io
import json
import os

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(BASE, "output")
DD = os.path.join(BASE, "dashboard", "data")

XMIN, XMAX, NBIN = -20.0, 20.0, 160


def pack(v, key_share):
    v = np.asarray(v, dtype=float)
    edges = np.linspace(XMIN, XMAX, NBIN + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    hist = np.histogram(np.clip(v, XMIN, XMAX), edges)[0]
    mu, sd = float(v.mean()), float(v.std())
    bw = (XMAX - XMIN) / NBIN
    pdf = np.exp(-0.5 * ((centers - mu) / sd) ** 2) / (sd * np.sqrt(2 * np.pi))
    norm = [round(float(x) * len(v) * bw, 4) for x in pdf]
    d = {"hist": hist.tolist(), "mu": round(mu, 2), "median": round(float(np.median(v)), 2),
         "sd": round(sd, 2), "norm": norm}
    d[key_share] = round(float((v > 0).mean() * 100), 1) if key_share == "pos_share" \
        else round(float((v < 0).mean() * 100), 1)
    return d


def main():
    p = pd.read_csv(os.path.join(OUT, "D1_持仓路径.csv"))
    payload = {"n": int(len(p)), "xmin": XMIN, "xmax": XMAX,
               "centers": [round(float(x), 2) for x in np.linspace(XMIN, XMAX, NBIN + 1)[:-1] + (XMAX - XMIN) / NBIN / 2],
               "gain": pack(p["max_gain"], "pos_share"),
               "dd": pack(p["max_dd"], "neg_share")}
    with io.open(os.path.join(DD, "dist_d1.js"), "w", encoding="utf-8") as f:
        f.write("window.__DIST_D1=")
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        f.write(";")
    print("dist_d1.js:", payload["n"], "条；gain mu", payload["gain"]["mu"],
          "pos", payload["gain"]["pos_share"], "；dd mu", payload["dd"]["mu"], "neg", payload["dd"]["neg_share"])


if __name__ == "__main__":
    main()
